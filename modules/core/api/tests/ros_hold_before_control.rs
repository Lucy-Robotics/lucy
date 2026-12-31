#![cfg(feature = "ros")]

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::bridge::BridgeState;
use lucy_api::controllers::TRAJECTORY_CONTROLLER;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::RouteTable;
use r2r::controller_manager_msgs::msg::{ControllerState, HardwareInterface};
use r2r::controller_manager_msgs::srv::{ListControllers, ListHardwareInterfaces};
use r2r::lucy_msgs::srv::ClientControl;
use r2r::sensor_msgs::msg::JointState;
use r2r::trajectory_msgs::msg::JointTrajectory;
use r2r::{Node, QosProfile};
use serde_json::{Value, json};
use tokio::sync::Mutex;
use tokio_tungstenite::tungstenite::Message;

static ONE_ROBOT_AT_A_TIME: Mutex<()> = Mutex::const_new(());

fn spawn_robot(asked: Arc<AtomicBool>, commands: Option<&[&str]>) -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_robot", "").unwrap();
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
    if let Some(commands) = commands {
        let command_interfaces: Vec<_> = commands
            .iter()
            .map(|name| HardwareInterface {
                name: (*name).to_owned(),
                ..Default::default()
            })
            .collect();
        let mut interfaces = node
            .create_service::<ListHardwareInterfaces::Service>(
                "/controller_manager/list_hardware_interfaces",
                QosProfile::services_default(),
            )
            .unwrap();
        tokio::spawn(async move {
            while let Some(request) = interfaces.next().await {
                let _ = request.respond(ListHardwareInterfaces::Response {
                    command_interfaces: command_interfaces.clone(),
                    ..Default::default()
                });
            }
        });
    }
    NodeHandle::spin(node)
}

async fn acquire(commands: Option<&[&str]>) -> (Value, bool) {
    let _alone = ONE_ROBOT_AT_A_TIME.lock().await;
    let asked = Arc::new(AtomicBool::new(false));
    let robot = spawn_robot(asked.clone(), commands);
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}/robot/stream", listener.local_addr().unwrap());
    let ros = lucy_api::ros_link::start().unwrap();
    tokio::spawn(lucy_api::serve(listener, ros.link));
    tokio::time::sleep(Duration::from_secs(1)).await;

    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    socket.next().await.unwrap().unwrap();
    socket.send(Message::Text("acquire".into())).await.unwrap();
    let reply: Value = loop {
        if let Message::Text(text) = socket.next().await.unwrap().unwrap() {
            break serde_json::from_str(&text).unwrap();
        }
    };
    ros.node.stop().await;
    robot.stop().await;
    (reply, asked.load(Ordering::SeqCst))
}

#[tokio::test(flavor = "multi_thread")]
async fn control_is_refused_while_the_robot_position_is_unknown() {
    let (reply, asked) = acquire(None).await;
    assert_eq!(reply["active_client"], "", "{reply}");
    assert!(reply.to_string().contains("current position"), "{reply}");
    assert!(!asked, "control was asked anyway");
}

#[tokio::test(flavor = "multi_thread")]
async fn control_is_refused_while_the_controllers_of_an_arm_are_not_loaded() {
    let (reply, asked) = acquire(Some(&["elbow/position"])).await;
    assert!(reply.to_string().contains("current position"), "{reply}");
    assert!(!asked, "control was asked anyway");
}

#[tokio::test(flavor = "multi_thread")]
async fn control_is_given_on_a_robot_without_actuators() {
    let (reply, asked) = acquire(Some(&[])).await;
    assert_eq!(reply["refused"], "", "{reply}");
    assert!(asked, "the registry was never asked");
}

/// An arm whose controller is listed as active, and reads its topic or not yet.
fn spawn_arm(controller: &'static str, controller_reads: bool) -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_arm", "").unwrap();
    let mut list = node
        .create_service::<ListControllers::Service>(
            "/controller_manager/list_controllers",
            QosProfile::services_default(),
        )
        .unwrap();
    let states = node
        .create_publisher::<JointState>("/joint_states", QosProfile::default())
        .unwrap();
    if controller_reads {
        let mut trajectories = node
            .subscribe::<JointTrajectory>(
                &format!("/{controller}/joint_trajectory"),
                QosProfile::default(),
            )
            .unwrap();
        tokio::spawn(async move { while trajectories.next().await.is_some() {} });
    }
    tokio::spawn(async move {
        while let Some(request) = list.next().await {
            let _ = request.respond(ListControllers::Response {
                controller: vec![ControllerState {
                    name: controller.into(),
                    state: "active".into(),
                    type_: TRAJECTORY_CONTROLLER.into(),
                    claimed_interfaces: vec!["elbow/position".into()],
                    ..Default::default()
                }],
            });
        }
    });
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_millis(20));
        loop {
            tick.tick().await;
            let _ = states.publish(&JointState {
                name: vec!["elbow".into()],
                position: vec![1.5],
                ..Default::default()
            });
        }
    });
    NodeHandle::spin(node)
}

/// Asks for control while a panel follows the arm, until the panel has seen the pose sent to hold it,
/// then once more just after the panel left.
/// A stopped node stays in the ROS graph: each test names its own `controller`.
async fn acquire_followed_arm(controller: &'static str, controller_reads: bool) -> [Value; 2] {
    let _alone = ONE_ROBOT_AT_A_TIME.lock().await;
    let registry = spawn_robot(Arc::default(), Some(&["elbow/position"]));
    let arm = spawn_arm(controller, controller_reads);
    let ros = lucy_api::ros_link::start().unwrap();
    let routes: RouteTable = serde_json::from_value(json!({ "topic": [{
        "name": "/*/joint_trajectory", "type": "trajectory_msgs/msg/JointTrajectory", "access": "both", "control": true
    }] }))
    .unwrap();
    let bridge = BridgeState::new(ros.node.clone(), Arc::new(routes), ros.link.clone());
    let app = lucy_api::router(ros.link).merge(lucy_api::bridge::router(bridge));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });

    let (mut panel, _) = tokio_tungstenite::connect_async(format!("ws://{address}/ros"))
        .await
        .unwrap();
    let follow = json!({ "op": "subscribe", "topic": format!("/{controller}/joint_trajectory"), "type": "trajectory_msgs/msg/JointTrajectory" });
    panel
        .send(Message::Text(follow.to_string().into()))
        .await
        .unwrap();
    let is_held = Arc::new(AtomicBool::new(false));
    let seen = is_held.clone();
    let panel = tokio::spawn(async move {
        while let Some(Ok(message)) = panel.next().await {
            if message.to_string().contains("elbow") {
                seen.store(true, Ordering::SeqCst);
            }
        }
    });

    let (mut socket, _) = tokio_tungstenite::connect_async(format!("ws://{address}/robot/stream"))
        .await
        .unwrap();
    socket.next().await.unwrap().unwrap();
    let mut ask = async || -> Value {
        socket.send(Message::Text("acquire".into())).await.unwrap();
        loop {
            match socket.next().await.unwrap().unwrap() {
                Message::Text(text) if text.contains("refused") => {
                    break serde_json::from_str(&text).unwrap();
                }
                _ => {}
            }
        }
    };
    let followed = tokio::time::timeout(Duration::from_secs(20), async {
        loop {
            let was_held = is_held.load(Ordering::SeqCst);
            let reply = ask().await;
            if was_held || reply["refused"] == "" {
                return reply;
            }
        }
    })
    .await
    .expect("the pose that holds the arm was never sent");
    panel.abort();
    tokio::time::sleep(Duration::from_millis(300)).await;
    let left = ask().await;
    ros.node.stop().await;
    arm.stop().await;
    registry.stop().await;
    [followed, left]
}

#[tokio::test(flavor = "multi_thread")]
async fn a_panel_that_follows_the_arm_is_not_taken_for_its_controller() {
    for reply in acquire_followed_arm("restarting_controller", false).await {
        assert!(reply.to_string().contains("current position"), "{reply}");
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn control_is_given_while_a_panel_follows_the_arm() {
    for reply in acquire_followed_arm("arm_controller", true).await {
        assert_eq!(reply["refused"], "", "{reply}");
    }
}
