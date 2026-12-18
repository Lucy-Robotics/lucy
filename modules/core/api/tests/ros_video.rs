#![cfg(feature = "ros")]

use std::sync::Arc;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

use futures_util::StreamExt;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::{RouteTable, StreamRoute};
use r2r::sensor_msgs::msg::CompressedImage;
use r2r::{Node, QosProfile};
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::{Error, Message};

const CAMERA: &str = "/video_test/camera";
const FRAME_BYTES: usize = 100_000;
const BACKLOG_IF_QUEUED: u32 = 50;

fn frame(seq: u32) -> Vec<u8> {
    let mut data = vec![0xAB; FRAME_BYTES];
    data[..4].copy_from_slice(&seq.to_le_bytes());
    data
}

fn seq_of(data: &[u8]) -> u32 {
    u32::from_le_bytes(data[..4].try_into().unwrap())
}

fn spawn_fake_camera(published: Arc<AtomicU32>) -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_camera", "").unwrap();
    let camera = node
        .create_publisher::<CompressedImage>(CAMERA, QosProfile::default())
        .unwrap();
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_millis(20));
        loop {
            tick.tick().await;
            let seq = published.fetch_add(1, Ordering::SeqCst) + 1;
            let _ = camera.publish(&CompressedImage {
                format: "jpeg".into(),
                data: frame(seq),
                ..Default::default()
            });
        }
    });
    NodeHandle::spin(node)
}

async fn spawn_api() -> (String, NodeHandle) {
    let ros = lucy_api::ros_link::start().unwrap();
    let routes = RouteTable {
        stream: vec![StreamRoute {
            kind: "video".into(),
            name: "/video_test/*".into(),
            msg_type: "sensor_msgs/msg/CompressedImage".into(),
            module: "video_stream".into(),
        }],
        ..Default::default()
    };
    let app = lucy_api::video::router(ros.node.clone(), Arc::new(routes));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
    (format!("ws://{address}/stream/video"), ros.node)
}

async fn next_frame(
    socket: &mut (impl futures_util::Stream<Item = Result<Message, Error>> + Unpin),
) -> Vec<u8> {
    loop {
        let message = timeout(Duration::from_secs(10), socket.next())
            .await
            .expect("no video frame")
            .unwrap()
            .unwrap();
        if let Message::Binary(data) = message {
            return data.to_vec();
        }
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_declared_camera_streams_its_latest_frames_as_raw_bytes() {
    let published = Arc::new(AtomicU32::new(0));
    let camera = spawn_fake_camera(published.clone());
    let (url, api) = spawn_api().await;

    match tokio_tungstenite::connect_async(format!("{url}?topic=/other/camera")).await {
        Err(Error::Http(response)) => assert_eq!(response.status(), 404),
        other => panic!("an undeclared topic opened: {:?}", other.map(|_| ())),
    }

    let (mut socket, _) = tokio_tungstenite::connect_async(format!("{url}?topic={CAMERA}"))
        .await
        .unwrap();
    let data = next_frame(&mut socket).await;
    assert_eq!(data.len(), FRAME_BYTES);
    assert_eq!(data[4..], frame(0)[4..]);

    tokio::time::sleep(Duration::from_secs(1)).await;
    let behind = published.load(Ordering::SeqCst);
    let mut read = 0;
    while seq_of(&next_frame(&mut socket).await) + 2 < behind {
        read += 1;
        assert!(
            read < BACKLOG_IF_QUEUED / 2,
            "the stream queued {read} old frames"
        );
    }

    api.stop().await;
    camera.stop().await;
}
