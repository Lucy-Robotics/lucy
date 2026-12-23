#![cfg(feature = "ros")]

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::ros_node::NodeHandle;
use r2r::controller_manager_msgs::msg::HardwareInterface;
use r2r::controller_manager_msgs::srv::ListHardwareInterfaces;
use r2r::lucy_msgs::srv::ClientControl;
use r2r::{Node, QosProfile};
use serde_json::Value;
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
