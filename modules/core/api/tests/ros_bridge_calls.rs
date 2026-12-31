#![cfg(feature = "ros")]

use std::sync::Arc;
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::bridge::BridgeState;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::RouteTable;
use r2r::lucy_msgs::action::ConfigurePipeline;
use r2r::lucy_msgs::srv::GetInt;
use r2r::std_msgs::msg::String as RosString;
use r2r::{Node, QosProfile};
use serde_json::{Value, json};
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

const WAIT: Duration = Duration::from_secs(10);
const COUNT: &str = "/bridge_calls/count";
const LATE: &str = "/bridge_calls/late";
const ABSENT: &str = "/bridge_calls/absent";
const CONFIGURE: &str = "/bridge_calls/configure";
const STATUS_TOPIC: &str = "/bridge_calls/status";
const FAKE_NODE: &str = "fake_bridge_calls";

fn spawn_fake_servers() -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), FAKE_NODE, "").unwrap();
    let mut count = node
        .create_service::<GetInt::Service>(COUNT, QosProfile::services_default())
        .unwrap();
    let mut goals = node
        .create_action_server::<ConfigurePipeline::Action>(CONFIGURE)
        .unwrap();
    let status = node
        .create_publisher::<RosString>(STATUS_TOPIC, QosProfile::default())
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = count.next().await {
            let _ = request.respond(GetInt::Response { value: 42 });
        }
    });
    tokio::spawn(async move {
        let _keep_publisher = status;
        while let Some(request) = goals.next().await {
            let slow = request.goal.robot_package == "slow";
            let (mut goal, mut cancel) = request.accept().unwrap();
            tokio::time::sleep(Duration::from_millis(200)).await;
            let feedback = ConfigurePipeline::Feedback {
                phase: "validate".into(),
                progress: 0.5,
                ..Default::default()
            };
            goal.publish_feedback(feedback).unwrap();
            if slow {
                if let Some(request) = cancel.next().await {
                    request.accept();
                }
                goal.cancel(ConfigurePipeline::Result::default()).unwrap();
            } else {
                tokio::time::sleep(Duration::from_millis(100)).await;
                let result = ConfigurePipeline::Result {
                    success: true,
                    config_name: "cfg".into(),
                    ..Default::default()
                };
                goal.succeed(result).unwrap();
            }
        }
    });
    NodeHandle::spin(node)
}

async fn spawn_bridge() -> (String, NodeHandle) {
    let routes: RouteTable = serde_json::from_value(json!({
        "service": [
            {"name": COUNT, "type": "lucy_msgs/srv/GetInt"},
            {"name": LATE, "type": "lucy_msgs/srv/GetInt"},
            {"name": ABSENT, "type": "lucy_msgs/srv/GetInt"},
            {"name": "/rosapi/*", "type": "*"}
        ],
        "action": [{"name": CONFIGURE, "type": "lucy_msgs/action/ConfigurePipeline"}]
    }))
    .unwrap();
    let ros = lucy_api::ros_link::start().unwrap();
    let state = BridgeState::new(ros.node.clone(), Arc::new(routes), ros.link);
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move {
        axum::serve(listener, lucy_api::bridge::router(state))
            .await
            .unwrap()
    });
    (format!("ws://{address}/ros"), ros.node)
}

async fn send(socket: &mut Socket, message: Value) {
    socket
        .send(Message::Text(message.to_string().into()))
        .await
        .unwrap();
}

async fn next_op(socket: &mut Socket, op: &str, id: &str) -> Value {
    timeout(WAIT, async {
        loop {
            if let Some(Ok(Message::Text(text))) = socket.next().await {
                let message: Value = serde_json::from_str(&text).unwrap();
                if message["op"] == op && message["id"] == id {
                    return message;
                }
            }
        }
    })
    .await
    .unwrap_or_else(|_| panic!("no {op} for {id}"))
}

async fn call(socket: &mut Socket, id: &str, service: &str, srv_type: &str, args: Value) -> Value {
    let request = json!({"op": "call_service", "id": id, "service": service, "type": srv_type,
                         "args": args, "timeout": 1.0});
    send(socket, request).await;
    next_op(socket, "service_response", id).await
}

async fn a_declared_service_answers_with_its_values(socket: &mut Socket) {
    let answer = timeout(WAIT, async {
        loop {
            let answer = call(socket, "count", COUNT, "lucy_msgs/GetInt", json!({})).await;
            if answer["result"] == true {
                return answer;
            }
        }
    })
    .await
    .expect("the count service never answered");
    assert_eq!(answer["values"]["value"], 42);
}

async fn an_undeclared_service_is_refused_at_once(socket: &mut Socket) {
    let answer = call(
        socket,
        "secret",
        "/secret",
        "std_srvs/srv/Trigger",
        json!({}),
    )
    .await;
    assert_eq!(answer["result"], false);
    assert!(answer["values"].as_str().unwrap().contains("not open"));
}

async fn rosapi_lists_the_publishers_of_a_topic(socket: &mut Socket) {
    let args = json!({"topic": STATUS_TOPIC});
    let answer = call(
        socket,
        "pubs",
        "/rosapi/publishers",
        "rosapi/Publishers",
        args,
    )
    .await;
    let publishers = answer["values"]["publishers"].as_array().unwrap();
    assert!(
        publishers.contains(&json!(format!("/{FAKE_NODE}"))),
        "{answer}"
    );
    let nodes = call(socket, "nodes", "/rosapi/nodes", "rosapi/Nodes", json!({})).await;
    let nodes = nodes["values"]["nodes"].as_array().unwrap();
    assert!(nodes.contains(&json!(format!("/{FAKE_NODE}"))), "{nodes:?}");
}

async fn rosapi_lists_the_topics_of_a_type(socket: &mut Socket) {
    let of_type = |kind: &str| json!({"type": kind});
    let strings = call(
        socket,
        "strings",
        "/rosapi/topics_for_type",
        "rosapi/TopicsForType",
        of_type("std_msgs/String"),
    )
    .await;
    let strings = strings["values"]["topics"].as_array().unwrap();
    assert!(strings.contains(&json!(STATUS_TOPIC)), "{strings:?}");
    let images = call(
        socket,
        "images",
        "/rosapi/topics_for_type",
        "rosapi/TopicsForType",
        of_type("sensor_msgs/msg/CompressedImage"),
    )
    .await;
    let images = images["values"]["topics"].as_array().unwrap();
    assert!(!images.contains(&json!(STATUS_TOPIC)), "{images:?}");
}

async fn an_action_goal_streams_feedback_then_its_result(socket: &mut Socket) {
    let goal = json!({"op": "send_action_goal", "id": "g1", "action": CONFIGURE,
                      "action_type": "lucy_msgs/action/ConfigurePipeline", "feedback": true,
                      "args": {"robot_package": "arm"}});
    send(socket, goal).await;
    let feedback = next_op(socket, "action_feedback", "g1").await;
    assert_eq!(feedback["values"]["phase"], "validate");
    let result = next_op(socket, "action_result", "g1").await;
    assert_eq!(result["result"], true);
    assert_eq!(result["status"], 4);
    assert_eq!(result["values"]["config_name"], "cfg");
}

async fn a_cancel_stops_a_running_goal(socket: &mut Socket) {
    let goal = json!({"op": "send_action_goal", "id": "g2", "action": CONFIGURE,
                      "action_type": "lucy_msgs/action/ConfigurePipeline", "feedback": true,
                      "args": {"robot_package": "slow"}});
    send(socket, goal).await;
    next_op(socket, "action_feedback", "g2").await;
    send(
        socket,
        json!({"op": "cancel_action_goal", "id": "g2", "action": CONFIGURE}),
    )
    .await;
    let result = next_op(socket, "action_result", "g2").await;
    assert_eq!(result["status"], 5);
}

#[tokio::test(flavor = "multi_thread")]
async fn the_bridge_answers_declared_services_actions_and_rosapi() {
    let servers = spawn_fake_servers();
    let (url, api) = spawn_bridge().await;
    tokio::time::sleep(Duration::from_millis(500)).await;
    let (mut socket, _) = tokio_tungstenite::connect_async(&url).await.unwrap();
    a_declared_service_answers_with_its_values(&mut socket).await;
    an_undeclared_service_is_refused_at_once(&mut socket).await;
    rosapi_lists_the_publishers_of_a_topic(&mut socket).await;
    rosapi_lists_the_topics_of_a_type(&mut socket).await;
    an_action_goal_streams_feedback_then_its_result(&mut socket).await;
    a_cancel_stops_a_running_goal(&mut socket).await;
    api.stop().await;
    servers.stop().await;
}

#[tokio::test(flavor = "multi_thread")]
async fn a_call_sent_before_its_service_exists_is_answered_once_it_does() {
    let (url, api) = spawn_bridge().await;
    let (mut socket, _) = tokio_tungstenite::connect_async(&url).await.unwrap();
    let request = json!({"op": "call_service", "id": "late", "service": LATE,
                         "type": "lucy_msgs/srv/GetInt", "args": {}});
    send(&mut socket, request).await;
    tokio::time::sleep(Duration::from_secs(1)).await;

    let mut node = Node::create(r2r::Context::create().unwrap(), "late_service", "").unwrap();
    let mut late = node
        .create_service::<GetInt::Service>(LATE, QosProfile::services_default())
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = late.next().await {
            let _ = request.respond(GetInt::Response { value: 7 });
        }
    });
    let server = NodeHandle::spin(node);

    let answer = next_op(&mut socket, "service_response", "late").await;
    assert_eq!(answer["values"]["value"], 7, "{answer}");
    api.stop().await;
    server.stop().await;
}

#[tokio::test(flavor = "multi_thread")]
async fn a_call_to_a_service_nobody_serves_says_it_is_unreachable() {
    let (url, api) = spawn_bridge().await;
    let (mut socket, _) = tokio_tungstenite::connect_async(&url).await.unwrap();
    let answer = call(
        &mut socket,
        "absent",
        ABSENT,
        "lucy_msgs/srv/GetInt",
        json!({}),
    )
    .await;
    assert_eq!(answer["result"], false);
    let message = answer["values"].as_str().unwrap();
    assert!(message.contains("not reachable"), "{message}");
    api.stop().await;
}

#[tokio::test(flavor = "multi_thread")]
async fn every_service_a_module_declares_can_be_called() {
    let catalog = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../../installer/modules.json"
    );
    let catalog: Value = serde_json::from_str(&std::fs::read_to_string(catalog).unwrap()).unwrap();
    let mut node = Node::create(r2r::Context::create().unwrap(), "declared_services", "").unwrap();
    let mut refused = Vec::new();
    for module in catalog["modules"].as_array().unwrap() {
        let services = module["api"]["service"].as_array();
        for service in services.into_iter().flatten() {
            let name = service["name"].as_str().unwrap();
            let kind = service["type"].as_str().unwrap();
            let answered_by_lucy_api = kind.starts_with("rosapi_msgs/");
            let is_pattern = kind.contains('*');
            if answered_by_lucy_api || is_pattern {
                continue;
            }
            if let Err(e) = node.create_client_untyped(name, kind, QosProfile::services_default()) {
                refused.push(format!("{name}: {e}"));
            }
        }
    }
    assert!(
        refused.is_empty(),
        "add their packages to IDL_PACKAGE_FILTER: {refused:#?}"
    );
}

#[tokio::test]
async fn every_topic_a_module_declares_can_be_read() {
    let catalog = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../../installer/modules.json"
    );
    let catalog: Value = serde_json::from_str(&std::fs::read_to_string(catalog).unwrap()).unwrap();
    let mut node = Node::create(r2r::Context::create().unwrap(), "declared_topics", "").unwrap();
    let mut refused = Vec::new();
    for module in catalog["modules"].as_array().unwrap() {
        for topic in module["api"]["topic"].as_array().into_iter().flatten() {
            let kind = topic["type"].as_str().unwrap();
            let is_pattern = kind.contains('*');
            let is_not_installed_with_lucy = kind.starts_with("audio_common_msgs/");
            if is_pattern || is_not_installed_with_lucy {
                continue;
            }
            if let Err(e) =
                node.subscribe_raw(&format!("/declared/{kind}"), kind, QosProfile::default())
            {
                refused.push(format!("{kind}: {e}"));
            }
        }
    }
    assert!(
        refused.is_empty(),
        "add their packages to IDL_PACKAGE_FILTER: {refused:#?}"
    );
}
