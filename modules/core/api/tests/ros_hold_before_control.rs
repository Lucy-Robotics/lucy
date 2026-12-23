#![cfg(feature = "ros")]

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use futures_util::{SinkExt, StreamExt};
use lucy_api::ros_node::NodeHandle;
use r2r::lucy_msgs::srv::ClientControl;
use r2r::{Node, QosProfile};
use serde_json::Value;
use tokio_tungstenite::tungstenite::Message;

fn spawn_registry(asked: Arc<AtomicBool>) -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_registry", "").unwrap();
    let mut control = node
        .create_service::<ClientControl::Service>("/lucy/control", QosProfile::services_default())
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = control.next().await {
            asked.store(true, Ordering::SeqCst);
            let active_client = request.message.client_id.clone();
            let _ = request.respond(ClientControl::Response {
                success: true,
                active_client,
                ..Default::default()
            });
        }
    });
    NodeHandle::spin(node)
}

#[tokio::test(flavor = "multi_thread")]
async fn control_is_refused_while_the_robot_position_is_unknown() {
    let asked = Arc::new(AtomicBool::new(false));
    let registry = spawn_registry(asked.clone());
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}/robot/stream", listener.local_addr().unwrap());
    let ros = lucy_api::ros_link::start().unwrap();
    tokio::spawn(lucy_api::serve(listener, ros.link));

    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    socket.next().await.unwrap().unwrap();
    socket.send(Message::Text("acquire".into())).await.unwrap();
    let reply: Value = loop {
        if let Message::Text(text) = socket.next().await.unwrap().unwrap() {
            break serde_json::from_str(&text).unwrap();
        }
    };

    assert_eq!(reply["active_client"], "", "{reply}");
    assert!(reply.to_string().contains("current position"), "{reply}");
    assert!(!asked.load(Ordering::SeqCst), "control was asked anyway");
    ros.node.stop().await;
    registry.stop().await;
}
