#![cfg(feature = "ros")]

use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::controllers::TRAJECTORY_CONTROLLER;
use lucy_api::frame::JointFrame;
use lucy_api::ros_node::NodeHandle;
use r2r::controller_manager_msgs::msg::ControllerState;
use r2r::controller_manager_msgs::srv::ListControllers;
use r2r::lucy_msgs::srv::ClientControl;
use r2r::sensor_msgs::msg::JointState;
use r2r::trajectory_msgs::msg::JointTrajectory;
use r2r::{Node, QosProfile};
use serde_json::Value;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

fn spawn_fake_robot() -> (
    impl futures_util::Stream<Item = JointTrajectory> + Unpin,
    NodeHandle,
) {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_robot", "").unwrap();
    let mut control = node
        .create_service::<ClientControl::Service>("/lucy/control", QosProfile::services_default())
        .unwrap();
    let mut list = node
        .create_service::<ListControllers::Service>(
            "/controller_manager/list_controllers",
            QosProfile::services_default(),
        )
        .unwrap();
    let states = node
        .create_publisher::<JointState>("/joint_states", QosProfile::default())
        .unwrap();
    let trajectories = node
        .subscribe::<JointTrajectory>("/arm_controller/joint_trajectory", QosProfile::default())
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = control.next().await {
            let active_client = if request.message.acquire {
                request.message.client_id.clone()
            } else {
                String::new()
            };
            let _ = request.respond(ClientControl::Response {
                success: true,
                active_client,
                message: String::new(),
            });
        }
    });
    tokio::spawn(async move {
        while let Some(request) = list.next().await {
            let arm = ControllerState {
                name: "arm_controller".into(),
                state: "active".into(),
                type_: TRAJECTORY_CONTROLLER.into(),
                claimed_interfaces: vec!["shoulder/position".into(), "elbow/position".into()],
                ..Default::default()
            };
            let _ = request.respond(ListControllers::Response {
                controller: vec![arm],
            });
        }
    });
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_millis(20));
        loop {
            tick.tick().await;
            let state = JointState {
                name: vec!["elbow".into(), "shoulder".into()],
                position: vec![1.5, -1.8],
                ..Default::default()
            };
            let _ = states.publish(&state);
        }
    });
    (trajectories, NodeHandle::spin(node))
}

async fn spawn_api() -> (String, NodeHandle) {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let ros = lucy_api::ros_link::start().unwrap();
    tokio::spawn(lucy_api::serve(listener, ros.link));
    (format!("ws://{address}/robot/stream"), ros.node)
}

async fn connect(url: &str) -> Socket {
    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    socket.next().await.unwrap().unwrap();
    socket
}

async fn acquire(socket: &mut Socket) -> Value {
    socket.send(Message::Text("acquire".into())).await.unwrap();
    control_reply(socket).await
}

async fn control_reply(socket: &mut Socket) -> Value {
    loop {
        if let Some(Ok(Message::Text(text))) = socket.next().await {
            return serde_json::from_str(&text).unwrap();
        }
    }
}

async fn take_control(socket: &mut Socket) {
    timeout(Duration::from_secs(15), async {
        while acquire(socket).await["active_client"] == "" {}
    })
    .await
    .expect("control was never given");
}

fn target(elbow: f32, shoulder: f32) -> Message {
    Message::Binary(
        JointFrame {
            seq: 1,
            t_us: 0,
            duration_ms: 50,
            joints: vec![elbow, shoulder],
        }
        .encode()
        .into(),
    )
}

#[tokio::test(flavor = "multi_thread")]
async fn control_holds_the_arm_then_only_the_active_client_moves_it() {
    let (mut trajectories, robot) = spawn_fake_robot();
    let (url, api) = spawn_api().await;
    let mut owner = connect(&url).await;
    let mut other = connect(&url).await;
    take_control(&mut owner).await;
    let held = timeout(Duration::from_millis(500), trajectories.next())
        .await
        .expect("control was given without holding the arm: it jumps to the controller's old goal")
        .unwrap();
    assert_eq!(held.joint_names, vec!["shoulder", "elbow"]);
    assert_eq!(held.points[0].positions, vec![f64::from(-1.8f32), 1.5]);
    while timeout(Duration::from_millis(200), trajectories.next())
        .await
        .is_ok()
    {}

    let sent = timeout(Duration::from_secs(10), async {
        loop {
            owner.send(target(0.25, 0.5)).await.unwrap();
            if let Ok(Some(sent)) = timeout(Duration::from_millis(200), trajectories.next()).await {
                return sent;
            }
        }
    })
    .await
    .expect("no trajectory from the active client");
    assert_eq!(sent.joint_names, vec!["shoulder", "elbow"]);
    assert_eq!(sent.points[0].positions, vec![0.5, 0.25]);
    assert_eq!(sent.points[0].time_from_start.nanosec, 50_000_000);

    other.send(target(9.0, 9.0)).await.unwrap();
    assert!(
        timeout(Duration::from_millis(500), trajectories.next())
            .await
            .is_err()
    );

    let (mut previous, mut new_owner) = (owner, other);
    let mid_move = (target(0.25, 0.5), vec![f64::from(-1.8f32), 1.5]);
    let sagging = (
        target(1.47, -1.79),
        vec![f64::from(-1.79f32), f64::from(1.47f32)],
    );
    for (last_target, held) in [mid_move, sagging] {
        previous.send(last_target).await.unwrap();
        timeout(Duration::from_secs(2), trajectories.next())
            .await
            .expect("no trajectory from the active client");
        new_owner
            .send(Message::Text("acquire".into()))
            .await
            .unwrap();
        let mut rounds = 0;
        while let Ok(Some(sent)) = timeout(Duration::from_millis(300), trajectories.next()).await {
            assert_eq!(sent.points[0].positions, held);
            rounds += 1;
            previous.send(target(9.0, 9.0)).await.unwrap();
        }
        assert!(rounds > 0, "control changed hands without holding the arm");
        assert_eq!(control_reply(&mut new_owner).await["refused"], "");
        std::mem::swap(&mut previous, &mut new_owner);
    }
    api.stop().await;
    robot.stop().await;
}
