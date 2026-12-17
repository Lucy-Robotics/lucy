use futures_util::{SinkExt, StreamExt};
use lucy_api::frame::JointFrame;
use tokio_tungstenite::tungstenite::Message;

async fn spawn_api() -> String {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(lucy_api::serve(listener));
    format!("ws://{address}/robot/stream")
}

#[tokio::test]
async fn a_streamed_target_comes_back_as_the_joint_state() {
    let (mut socket, _) = tokio_tungstenite::connect_async(spawn_api().await)
        .await
        .unwrap();
    let target = JointFrame {
        seq: 42,
        t_us: 1,
        duration_ms: 50,
        joints: vec![0.5; 6],
    };
    socket
        .send(Message::Binary(target.encode().into()))
        .await
        .unwrap();
    let Some(Ok(Message::Binary(reply))) = socket.next().await else {
        panic!("no state")
    };
    assert_eq!(JointFrame::decode(&reply), Ok(target));
}

#[tokio::test]
async fn a_malformed_target_is_ignored_and_the_stream_stays_open() {
    let (mut socket, _) = tokio_tungstenite::connect_async(spawn_api().await)
        .await
        .unwrap();
    socket
        .send(Message::Binary(vec![1, 2, 3].into()))
        .await
        .unwrap();
    let target = JointFrame {
        seq: 1,
        t_us: 1,
        duration_ms: 50,
        joints: vec![0.0],
    };
    socket
        .send(Message::Binary(target.encode().into()))
        .await
        .unwrap();
    let Some(Ok(Message::Binary(reply))) = socket.next().await else {
        panic!("no state")
    };
    assert_eq!(JointFrame::decode(&reply).unwrap().seq, 1);
}
