use std::fs;
use std::net::{Ipv4Addr, SocketAddr};
use std::path::PathBuf;

use axum::Router;
use axum::extract::Request;
use axum::extract::ws::WebSocketUpgrade;
use axum::routing::any;
use futures_util::{SinkExt, StreamExt};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::tungstenite::{Message, client::IntoClientRequest};

/// Answers with the path it got, and sends back the first message of a WebSocket.
fn program() -> Router {
    let echo = async |upgrade: WebSocketUpgrade| {
        upgrade.on_upgrade(async |mut socket| {
            let message = socket.recv().await.unwrap().unwrap();
            socket.send(message).await.unwrap();
        })
    };
    let path = async |request: Request| request.uri().to_string();
    Router::new()
        .route("/", any(echo))
        .route("/ros", any(echo))
        .fallback(path)
}

async fn serve(listener: TcpListener, app: Router) -> u16 {
    let port = listener.local_addr().unwrap().port();
    let app = app.into_make_service_with_connect_info::<SocketAddr>();
    tokio::spawn(axum::serve(listener, app).into_future());
    port
}

async fn free(ports: impl IntoIterator<Item = u16>) -> TcpListener {
    for port in ports {
        if let Ok(listener) = TcpListener::bind((Ipv4Addr::LOCALHOST, port)).await {
            return listener;
        }
    }
    panic!("no free port");
}

struct Panel {
    port: u16,
    robot: u16,
    folder: PathBuf,
}

impl Panel {
    async fn start(test: &str) -> Self {
        let robot = serve(free(21000..=21999).await, program()).await;
        let folder = std::env::temp_dir().join(format!("lucy_relay_{test}_{}", std::process::id()));
        fs::create_dir_all(&folder).unwrap();
        let instances =
            format!(r#"[{{"port_of":{{"core.api@arm":{robot},"core.zenohd@arm":1}}}}]"#);
        fs::write(folder.join("instances.json"), instances).unwrap();
        fs::write(folder.join("lucyd.ws"), format!("127.0.0.1:{robot}\n")).unwrap();
        let app = lucy_api::panel::router(&folder, folder.clone(), Router::new());
        let port = serve(free([0]).await, app).await;
        Self {
            port,
            robot,
            folder,
        }
    }

    async fn get(&self, path: &str, headers: &str) -> String {
        let mut stream = TcpStream::connect((Ipv4Addr::LOCALHOST, self.port))
            .await
            .unwrap();
        let request = format!("GET {path} HTTP/1.1\r\nConnection: close\r\n{headers}\r\n");
        stream.write_all(request.as_bytes()).await.unwrap();
        let mut reply = String::new();
        stream.read_to_string(&mut reply).await.unwrap();
        reply
    }

    async fn echo(&self, path: &str) -> Message {
        let url = format!("ws://localhost:{}{path}", self.port);
        let request = url.into_client_request().unwrap();
        let (mut socket, _) = tokio_tungstenite::connect_async(request).await.unwrap();
        socket.send(Message::text("hello")).await.unwrap();
        socket.next().await.unwrap().unwrap()
    }
}

impl Drop for Panel {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.folder);
    }
}

#[tokio::test]
async fn the_panel_reaches_the_robot_lucyd_runs() {
    let panel = Panel::start("http").await;
    let reply = panel.get("/api/mesh?name=arm", "Host: localhost\r\n").await;
    assert!(reply.ends_with("\r\n\r\n/mesh?name=arm"), "{reply}");
    let path = format!("/api-port/{}/robot/joints", panel.robot);
    let reply = panel.get(&path, "Host: localhost\r\n").await;
    assert!(reply.ends_with("\r\n\r\n/robot/joints"), "{reply}");
}

#[tokio::test]
async fn websockets_go_through_to_lucyd_and_to_the_robot() {
    let panel = Panel::start("ws").await;
    let robot = format!("/api-port/{}/ros", panel.robot);
    for path in ["/lucyd", "/api/ros", &robot] {
        assert_eq!(panel.echo(path).await, Message::text("hello"), "{path}");
    }
}

#[tokio::test]
async fn only_a_browser_on_this_machine_reaches_lucyd() {
    let panel = Panel::start("guard").await;
    for headers in [
        "Host: 192.168.1.20:4004\r\n",
        "Host: lucy.example.com\r\n",
        "Host: localhost\r\nX-Forwarded-For: 8.8.8.8\r\n",
    ] {
        let reply = panel.get("/lucyd", headers).await;
        assert!(reply.starts_with("HTTP/1.1 403"), "{headers}{reply}");
    }
}

#[tokio::test]
async fn a_port_outside_the_ones_of_the_robots_is_refused() {
    let panel = Panel::start("ports").await;
    let reply = panel.get("/api-port/22/", "Host: localhost\r\n").await;
    assert!(reply.starts_with("HTTP/1.1 404"), "{reply}");
    let reply = panel.get("/api-port/22/x", "Host: localhost\r\n").await;
    assert!(reply.starts_with("HTTP/1.1 404"), "{reply}");
}
