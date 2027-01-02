use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::frame::JointFrame;
use lucy_api::robot::{ControlReply, Request, RobotLink};
use serde_json::Value;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

async fn spawn_api() -> String {
    spawn_api_on(lucy_api::loopback::loopback()).await
}

async fn spawn_api_on(link: RobotLink) -> String {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(lucy_api::serve(listener, link));
    format!("ws://{address}/robot/stream")
}

async fn next_text(socket: &mut Socket) -> Value {
    let Some(Ok(Message::Text(text))) = socket.next().await else {
        panic!("no text message")
    };
    serde_json::from_str(&text).unwrap()
}

async fn next_frame(socket: &mut Socket) -> JointFrame {
    let Some(Ok(Message::Binary(bytes))) = socket.next().await else {
        panic!("no joint state")
    };
    JointFrame::decode(&bytes).unwrap()
}

async fn connect(url: &str) -> (Socket, String) {
    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    let client_id = next_text(&mut socket).await["client_id"]
        .as_str()
        .unwrap()
        .to_owned();
    (socket, client_id)
}

async fn acquire(socket: &mut Socket) -> Value {
    socket.send(Message::Text("acquire".into())).await.unwrap();
    next_text(socket).await
}

#[tokio::test]
async fn a_client_that_names_itself_keeps_its_name() {
    let url = spawn_api().await;
    let (_socket, client_id) = connect(&format!("{url}?client_id=cp_1_ab")).await;
    assert_eq!(client_id, "cp_1_ab");
}

fn target(seq: u32) -> Message {
    Message::Binary(
        JointFrame {
            seq,
            t_us: 1,
            duration_ms: 50,
            joints: vec![0.5; 6],
        }
        .encode()
        .into(),
    )
}

#[tokio::test]
async fn acquiring_control_makes_the_client_active() {
    let (mut socket, client_id) = connect(&spawn_api().await).await;
    let reply = acquire(&mut socket).await;
    assert_eq!(reply["active_client"], client_id.as_str());
    assert_eq!(reply["refused"], "");
}

#[tokio::test]
async fn a_target_from_the_active_client_comes_back_as_the_joint_state() {
    let (mut socket, _) = connect(&spawn_api().await).await;
    acquire(&mut socket).await;
    socket.send(target(42)).await.unwrap();
    assert_eq!(next_frame(&mut socket).await.seq, 42);
}

#[tokio::test]
async fn a_target_from_a_client_without_control_is_dropped() {
    let url = spawn_api().await;
    let (mut owner, _) = connect(&url).await;
    let (mut other, _) = connect(&url).await;
    acquire(&mut owner).await;
    other.send(target(1)).await.unwrap();
    assert!(
        timeout(Duration::from_millis(200), owner.next())
            .await
            .is_err()
    );
}

#[tokio::test]
async fn closing_the_socket_releases_control() {
    let url = spawn_api().await;
    let (mut owner, _) = connect(&url).await;
    acquire(&mut owner).await;
    owner.close(None).await.unwrap();
    let (mut next, _) = connect(&url).await;
    for _ in 0..50 {
        next.send(Message::Text("release".into())).await.unwrap();
        if next_text(&mut next).await["active_client"] == "" {
            return;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    panic!("control was not released");
}

#[tokio::test]
async fn the_old_socket_of_a_client_that_reconnected_does_not_release_its_control() {
    let link = lucy_api::loopback::loopback();
    let url = format!("{}?client_id=cp_1_ab", spawn_api_on(link.clone()).await);
    let (mut dropped, _) = connect(&url).await;
    let (mut reconnected, client_id) = connect(&url).await;
    acquire(&mut reconnected).await;
    dropped.close(None).await.unwrap();
    tokio::time::sleep(Duration::from_millis(300)).await;
    assert!(link.is_active(&client_id));
    reconnected.close(None).await.unwrap();
    let mut active = link.active_client.subscribe();
    timeout(Duration::from_secs(2), active.wait_for(String::is_empty))
        .await
        .expect("the last socket releases control")
        .unwrap();
}

#[tokio::test]
async fn a_malformed_target_is_ignored_and_the_stream_stays_open() {
    let (mut socket, _) = connect(&spawn_api().await).await;
    acquire(&mut socket).await;
    socket
        .send(Message::Binary(vec![1, 2, 3].into()))
        .await
        .unwrap();
    socket.send(target(1)).await.unwrap();
    assert_eq!(next_frame(&mut socket).await.seq, 1);
}

#[tokio::test]
async fn the_stream_tells_when_there_is_a_description_and_each_time_it_changes() {
    let link = lucy_api::loopback::loopback();
    link.description.send_replace("<robot/>".into());
    let url = spawn_api_on(link.clone()).await;
    let (mut socket, _) = connect(&url).await;
    assert_eq!(next_text(&mut socket).await["description"], "changed");
    link.description.send_replace("<robot name=\"b\"/>".into());
    assert_eq!(next_text(&mut socket).await["description"], "changed");
}

#[tokio::test]
async fn a_new_joint_order_disconnects_the_clients_that_know_the_old_one() {
    let link = lucy_api::loopback::loopback();
    let url = spawn_api_on(link.clone()).await;
    let (mut socket, _) = connect(&url).await;
    link.joint_names
        .send_replace(vec!["shoulder".into(), "elbow".into()]);
    acquire(&mut socket).await;
    link.joint_names
        .send_replace(vec!["elbow".into(), "shoulder".into()]);
    let _ = socket.send(target(1)).await;
    while let Some(Ok(message)) = socket.next().await {
        assert!(
            !message.is_binary(),
            "a target in the old order got through"
        );
    }
    let mut active = link.active_client.subscribe();
    timeout(Duration::from_secs(2), active.wait_for(String::is_empty))
        .await
        .expect("control is released")
        .unwrap();
    assert!(
        link.targets.borrow().is_none(),
        "a target in the old order was accepted"
    );
}

#[tokio::test]
async fn a_joint_order_that_changes_during_a_request_disconnects_the_client() {
    let (link, mut requests) = RobotLink::new();
    let (mut socket, _) = connect(&spawn_api_on(link.clone()).await).await;
    socket.send(Message::Text("acquire".into())).await.unwrap();
    let Some(Request::Control { reply, .. }) = requests.control.recv().await else {
        panic!("control was not asked")
    };
    for order in [["shoulder", "elbow"], ["elbow", "shoulder"]] {
        link.joint_names
            .send_replace(order.map(String::from).into());
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let _ = reply.send(ControlReply {
        active_client: String::new(),
        refused: String::new(),
    });
    let _ = socket.send(target(1)).await;
    let is_closed = async { while let Some(Ok(_)) = socket.next().await {} };
    let is_closed = timeout(Duration::from_secs(1), is_closed).await.is_ok();
    let is_accepted = link.targets.borrow().is_some();
    assert_eq!((is_closed, is_accepted), (true, false));
}

#[tokio::test]
async fn only_a_client_that_went_silent_as_without_network_loses_control() {
    let link = lucy_api::loopback::loopback();
    let url = spawn_api_on(link.clone()).await;
    let (mut idle, _) = connect(&url).await;
    let (mut lost, _) = connect(&url).await;
    acquire(&mut lost).await;
    let reading = tokio::spawn(async move { while let Some(Ok(_)) = idle.next().await {} });
    let mut active = link.active_client.subscribe();
    timeout(Duration::from_secs(15), active.wait_for(String::is_empty))
        .await
        .expect("control is released")
        .unwrap();
    assert!(
        !reading.is_finished(),
        "a client that answers stays connected"
    );
}
