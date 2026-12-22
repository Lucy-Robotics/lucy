#![cfg(feature = "ros")]

use std::time::{Duration, Instant};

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
use tokio::sync::mpsc;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

const MEASURED_ELBOW: f64 = 1.5;
const MEASURED_SHOULDER: f64 = -1.75;

fn spawn_fake_robot() -> (
    impl futures_util::Stream<Item = JointTrajectory> + Unpin,
    mpsc::UnboundedReceiver<Instant>,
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
    let (calls, control_calls) = mpsc::unbounded_channel();
    tokio::spawn(async move {
        while let Some(request) = control.next().await {
            let _ = calls.send(Instant::now());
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
                position: vec![MEASURED_ELBOW, MEASURED_SHOULDER],
                ..Default::default()
            };
            let _ = states.publish(&state);
        }
    });
    (trajectories, control_calls, NodeHandle::spin(node))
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

async fn held_before_control(
    trajectories: &mut (impl futures_util::Stream<Item = JointTrajectory> + Unpin),
    control_calls: &mut mpsc::UnboundedReceiver<Instant>,
) -> usize {
    control_calls.recv().await.expect("control was not asked");
    let mut held = 0;
    while let Ok(Some(sent)) = timeout(Duration::from_millis(100), trajectories.next()).await {
        assert_eq!(
            sent.points[0].positions,
            vec![MEASURED_SHOULDER, MEASURED_ELBOW],
            "the robot was sent away from where it is"
        );
        held += 1;
    }
    held
}

#[tokio::test(flavor = "multi_thread")]
async fn only_the_active_client_reaches_the_trajectory_controller() {
    let (mut trajectories, mut control_calls, robot) = spawn_fake_robot();
    let (url, api) = spawn_api().await;
    let mut owner = connect(&url).await;
    let mut other = connect(&url).await;
    take_control(&mut owner).await;
    let held = held_before_control(&mut trajectories, &mut control_calls).await;
    assert!(held >= 4, "only {held} hold commands before control");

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
    api.stop().await;
    robot.stop().await;
}
