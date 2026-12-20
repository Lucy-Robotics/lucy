#![cfg(feature = "ros")]

mod support;

use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

use futures_util::{SinkExt, Stream, StreamExt};
use lucy_api::controllers::TRAJECTORY_CONTROLLER;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::{DelegateRoute, RouteTable};
use r2r::builtin_interfaces::msg::{Duration as RosDuration, Time};
use r2r::controller_manager_msgs::msg::ControllerState;
use r2r::controller_manager_msgs::srv::ListControllers;
use r2r::lucy_msgs::srv::ClientControl;
use r2r::sensor_msgs::msg::JointState;
use r2r::std_msgs::msg::Header;
use r2r::std_srvs::srv::SetBool;
use r2r::trajectory_msgs::msg::{JointTrajectory, JointTrajectoryPoint};
use r2r::{Node, QosProfile};
use serde_json::Value;
use tokio::sync::mpsc;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

const LEADER: &str = "teleop_leader";
const TARGETS: &str = "/test_leader/targets";
const FOLLOW: &str = "/test_leader/follow";

struct FakeRobot {
    trajectories: Box<dyn Stream<Item = JointTrajectory> + Unpin + Send>,
    follow_calls: mpsc::UnboundedReceiver<bool>,
    node: NodeHandle,
}

fn spawn_fake_robot_and_leader() -> FakeRobot {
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
    let mut follow = node
        .create_service::<SetBool::Service>(FOLLOW, QosProfile::services_default())
        .unwrap();
    let states = node
        .create_publisher::<JointState>("/joint_states", QosProfile::default())
        .unwrap();
    let leader = node
        .create_publisher::<JointTrajectory>(TARGETS, QosProfile::default())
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
    let (calls, follow_calls) = mpsc::unbounded_channel();
    tokio::spawn(async move {
        while let Some(request) = follow.next().await {
            let _ = calls.send(request.message.data);
            let _ = request.respond(SetBool::Response {
                success: true,
                message: String::new(),
            });
        }
    });
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_millis(20));
        loop {
            tick.tick().await;
            let _ = states.publish(&JointState {
                header: read_at_100_s(),
                name: vec!["elbow".into(), "shoulder".into()],
                position: vec![0.0, 0.0],
                ..Default::default()
            });
            let _ = leader.publish(&JointTrajectory {
                header: read_at_100_s(),
                joint_names: vec!["shoulder".into(), "elbow".into()],
                points: vec![JointTrajectoryPoint {
                    positions: vec![0.5, 0.25],
                    time_from_start: RosDuration {
                        sec: 0,
                        nanosec: 50_000_000,
                    },
                    ..Default::default()
                }],
            });
        }
    });
    FakeRobot {
        trajectories: Box::new(trajectories),
        follow_calls,
        node: NodeHandle::spin(node),
    }
}

fn read_at_100_s() -> Header {
    Header {
        stamp: Time {
            sec: 100,
            nanosec: 0,
        },
        ..Default::default()
    }
}

async fn spawn_api(journal: &Path) -> (String, NodeHandle) {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let ros = lucy_api::ros_link::start().unwrap();
    ros.link.journal.open(journal.to_owned());
    let routes = RouteTable {
        delegate: vec![DelegateRoute {
            name: LEADER.into(),
            targets: TARGETS.into(),
            follow: FOLLOW.into(),
            module: "teleop_leader".into(),
        }],
        ..Default::default()
    };
    lucy_api::ros_delegation::start(
        ros.node.clone(),
        ros.link.clone(),
        Arc::new(routes),
        ros.delegations,
    );
    tokio::spawn(lucy_api::serve(listener, ros.link));
    (format!("ws://{address}/robot/stream"), ros.node)
}

async fn connect(url: &str) -> Socket {
    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    socket.next().await.unwrap().unwrap();
    socket
}

async fn say(socket: &mut Socket, text: &str) -> Value {
    socket.send(Message::Text(text.into())).await.unwrap();
    loop {
        if let Some(Ok(Message::Text(reply))) = socket.next().await {
            return serde_json::from_str(&reply).unwrap();
        }
    }
}

async fn next_follow_call(robot: &mut FakeRobot) -> bool {
    timeout(Duration::from_secs(5), robot.follow_calls.recv())
        .await
        .expect("the follow service was not called")
        .unwrap()
}

fn follow_was_not_called(robot: &mut FakeRobot) {
    assert!(
        robot.follow_calls.try_recv().is_err(),
        "a refused delegation called the follow service"
    );
}

async fn reaches_the_controller(robot: &mut FakeRobot) -> JointTrajectory {
    timeout(Duration::from_secs(10), robot.trajectories.next())
        .await
        .expect("no trajectory reached the controller")
        .unwrap()
}

async fn stays_still(robot: &mut FakeRobot) {
    let drain = tokio::time::sleep(Duration::from_millis(300));
    tokio::pin!(drain);
    loop {
        tokio::select! {
            _ = &mut drain => break,
            _ = robot.trajectories.next() => {}
        }
    }
    assert!(
        timeout(Duration::from_millis(800), robot.trajectories.next())
            .await
            .is_err(),
        "a trajectory reached the controller after the delegation ended"
    );
}

fn every_delegation_is_in_the_journal(path: &Path) {
    let count = |lines: &[Value], action: &str, refused: bool| {
        lines
            .iter()
            .filter(|line| line["action"] == action && (line["error"] != "") == refused)
            .count()
    };
    let lines = support::journal_lines(path, |lines| count(lines, "delegation_ended", false) >= 4);
    assert_eq!(count(&lines, "delegation_ended", false), 4);
    assert_eq!(count(&lines, "delegate", true), 3);
    assert_eq!(count(&lines, "delegate", false), 4);
    assert_eq!(count(&lines, "acquire", false), 3);
    assert_eq!(count(&lines, "release", false), 1);
    assert!(count(&lines, "in_control", false) >= 3);
    let first = lines.iter().find(|line| line["action"] == "acquire");
    assert!(
        first.unwrap()["client"]
            .as_str()
            .unwrap()
            .starts_with("lucy_api_")
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn the_leader_moves_the_robot_only_while_the_client_in_control_delegates_to_it() {
    let mut robot = spawn_fake_robot_and_leader();
    let folder = support::journal_folder("delegation");
    let journal = folder.join("api.jsonl");
    let (url, api) = spawn_api(&journal).await;
    let mut owner = connect(&url).await;
    let mut other = connect(&url).await;

    assert_eq!(
        say(&mut owner, "delegate teleop_leader").await["refused"],
        "only the client in control can delegate"
    );
    stays_still(&mut robot).await;

    assert_ne!(say(&mut owner, "acquire").await["active_client"], "");
    assert_eq!(
        say(&mut other, "delegate teleop_leader").await["refused"],
        "only the client in control can delegate"
    );
    assert_eq!(
        say(&mut owner, "delegate nobody").await["refused"],
        "no installed module offers this delegation"
    );
    stays_still(&mut robot).await;
    follow_was_not_called(&mut robot);

    let reply = say(&mut owner, "delegate teleop_leader").await;
    assert_eq!(
        (reply["delegate"].as_str(), reply["refused"].as_str()),
        (Some(LEADER), Some(""))
    );
    assert!(next_follow_call(&mut robot).await);
    let sent = reaches_the_controller(&mut robot).await;
    assert_eq!(sent.joint_names, vec!["shoulder", "elbow"]);
    assert_eq!(sent.points[0].positions, vec![0.5, 0.25]);
    assert_eq!(sent.points[0].time_from_start.nanosec, 50_000_000);
    assert_eq!(sent.header.stamp, read_at_100_s().stamp);

    say(&mut owner, "release").await;
    assert!(!next_follow_call(&mut robot).await);
    stays_still(&mut robot).await;

    say(&mut owner, "acquire").await;
    say(&mut owner, "delegate teleop_leader").await;
    assert!(next_follow_call(&mut robot).await);
    reaches_the_controller(&mut robot).await;
    say(&mut other, "acquire").await;
    assert!(!next_follow_call(&mut robot).await);
    stays_still(&mut robot).await;

    say(&mut other, "delegate teleop_leader").await;
    assert!(next_follow_call(&mut robot).await);
    reaches_the_controller(&mut robot).await;
    say(&mut other, "undelegate").await;
    assert!(!next_follow_call(&mut robot).await);
    stays_still(&mut robot).await;

    say(&mut other, "delegate teleop_leader").await;
    assert!(next_follow_call(&mut robot).await);
    reaches_the_controller(&mut robot).await;
    other.close(None).await.unwrap();
    assert!(!next_follow_call(&mut robot).await);
    stays_still(&mut robot).await;
    every_delegation_is_in_the_journal(&journal);
    std::fs::remove_dir_all(folder).unwrap();
    api.stop().await;
    robot.node.stop().await;
}
