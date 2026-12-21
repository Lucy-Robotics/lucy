#![cfg(feature = "ros")]

mod support;

use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use lucy_api::bridge::BridgeState;
use lucy_api::robot::RobotLink;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::RouteTable;
use r2r::sensor_msgs::msg::CompressedImage;
use r2r::std_msgs::msg::String as RosString;
use r2r::trajectory_msgs::msg::JointTrajectory;
use r2r::{Node, QosProfile};
use serde_json::{Value, json};
use tokio::sync::mpsc;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

const WAIT: Duration = Duration::from_secs(10);
const PREFIX: &str = "/bridge_test";

struct FakeRobot {
    selected: mpsc::UnboundedReceiver<String>,
    trajectories: mpsc::UnboundedReceiver<JointTrajectory>,
    node: NodeHandle,
}

fn spawn_fake_robot(prefix: &str) -> FakeRobot {
    let ctx = r2r::Context::create().unwrap();
    let mut node = Node::create(ctx, &format!("fake{}", prefix.replace('/', "_")), "").unwrap();
    let latched = QosProfile::default().keep_last(1).transient_local();
    let robots = node
        .create_publisher::<RosString>(&format!("{prefix}/robots"), latched)
        .unwrap();
    robots
        .publish(&RosString {
            data: r#"["arm"]"#.into(),
        })
        .unwrap();
    let camera = node
        .create_publisher::<CompressedImage>(&format!("{prefix}/camera"), QosProfile::default())
        .unwrap();
    let mut select = node
        .subscribe::<RosString>(&format!("{prefix}/select"), QosProfile::default())
        .unwrap();
    let mut trajectory = node
        .subscribe::<JointTrajectory>(
            &format!("{prefix}/arm/joint_trajectory"),
            QosProfile::default(),
        )
        .unwrap();
    let (selected_tx, selected) = mpsc::unbounded_channel();
    let (trajectories_tx, trajectories) = mpsc::unbounded_channel();
    tokio::spawn(async move {
        while let Some(message) = select.next().await {
            let _ = selected_tx.send(message.data);
        }
    });
    tokio::spawn(async move {
        while let Some(message) = trajectory.next().await {
            let _ = trajectories_tx.send(message);
        }
    });
    tokio::spawn(async move {
        let _keep_latched_publisher = robots;
        let mut tick = tokio::time::interval(Duration::from_millis(50));
        loop {
            tick.tick().await;
            let image = CompressedImage {
                format: "jpeg".into(),
                data: vec![255, 216, 0],
                ..Default::default()
            };
            let _ = camera.publish(&image);
        }
    });
    FakeRobot {
        selected,
        trajectories,
        node: NodeHandle::spin(node),
    }
}

fn routes(prefix: &str) -> RouteTable {
    serde_json::from_value(json!({
        "topic": [
            {"name": format!("{prefix}/robots"), "type": "std_msgs/msg/String", "access": "subscribe"},
            {"name": format!("{prefix}/select"), "type": "std_msgs/msg/String", "access": "publish"},
            {"name": format!("{prefix}/camera"), "type": "sensor_msgs/msg/CompressedImage", "access": "subscribe"},
            {"name": format!("{prefix}/shared"), "type": "std_msgs/msg/String", "access": "subscribe"},
            {"name": format!("{prefix}/statics"), "type": "std_msgs/msg/String", "access": "subscribe"},
            {"name": format!("{prefix}/mixed"), "type": "std_msgs/msg/String", "access": "subscribe"},
            {"name": format!("{prefix}/paced"), "type": "std_msgs/msg/String", "access": "subscribe"},
            {"name": "*/joint_trajectory", "type": "trajectory_msgs/msg/JointTrajectory",
             "access": "publish", "control": true}
        ]
    }))
    .unwrap()
}

async fn spawn_bridge(prefix: &str) -> (String, RobotLink, NodeHandle) {
    let ros = lucy_api::ros_link::start().unwrap();
    let state = BridgeState::new(ros.node.clone(), Arc::new(routes(prefix)), ros.link.clone());
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move {
        axum::serve(listener, lucy_api::bridge::router(state))
            .await
            .unwrap()
    });
    (format!("ws://{address}/ros"), ros.link, ros.node)
}

async fn connect(url: &str) -> Socket {
    tokio_tungstenite::connect_async(url).await.unwrap().0
}

async fn send(socket: &mut Socket, message: Value) {
    socket
        .send(Message::Text(message.to_string().into()))
        .await
        .unwrap();
}

async fn next_op(socket: &mut Socket, op: &str) -> Value {
    timeout(WAIT, async {
        loop {
            if let Some(Ok(Message::Text(text))) = socket.next().await {
                let message: Value = serde_json::from_str(&text).unwrap();
                if message["op"] == op {
                    return message;
                }
            }
        }
    })
    .await
    .unwrap_or_else(|_| panic!("no {op} message"))
}

async fn a_latched_topic_published_before_the_client_reaches_it(url: &str) {
    let topic = format!("{PREFIX}/robots");

    let mut matched = connect(url).await;
    send(
        &mut matched,
        json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "std_msgs/msg/String"}),
    )
    .await;
    let message = next_op(&mut matched, "publish").await;
    assert_eq!(message["topic"], topic.as_str());
    assert_eq!(message["msg"]["data"], r#"["arm"]"#);

    let mut asked = connect(url).await;
    let qos = json!({"durability": "transient_local", "reliability": "reliable", "depth": 1});
    send(&mut asked, json!({"op": "subscribe", "id": "s2", "topic": topic, "type": "std_msgs/msg/String", "qos": qos})).await;
    assert_eq!(
        next_op(&mut asked, "publish").await["msg"]["data"],
        r#"["arm"]"#
    );
}

async fn an_undeclared_topic_is_refused_with_a_status(url: &str) {
    let mut socket = connect(url).await;
    send(
        &mut socket,
        json!({"op": "subscribe", "id": "s1", "topic": "/secret", "type": "std_msgs/msg/String"}),
    )
    .await;
    let status = next_op(&mut socket, "status").await;
    assert_eq!(status["level"], "error");
    assert!(status["msg"].as_str().unwrap().contains("not open"));
    send(&mut socket, json!({"op": "advertise", "topic": format!("{PREFIX}/robots"), "type": "std_msgs/msg/String"})).await;
    assert!(
        next_op(&mut socket, "status").await["msg"]
            .as_str()
            .unwrap()
            .contains("not open for publishing")
    );
}

async fn publish_until<T>(
    socket: &mut Socket,
    topic: &str,
    msg: Value,
    received: &mut mpsc::UnboundedReceiver<T>,
) -> Option<T> {
    timeout(WAIT, async {
        loop {
            send(socket, json!({"op": "publish", "topic": topic, "msg": msg})).await;
            if let Ok(Some(value)) = timeout(Duration::from_millis(200), received.recv()).await {
                return value;
            }
        }
    })
    .await
    .ok()
}

async fn a_declared_topic_relays_what_the_client_publishes(url: &str, robot: &mut FakeRobot) {
    let mut socket = connect(url).await;
    let topic = format!("{PREFIX}/select");
    send(
        &mut socket,
        json!({"op": "advertise", "topic": topic, "type": "std_msgs/String"}),
    )
    .await;
    let selected = publish_until(
        &mut socket,
        &topic,
        json!({"data": "arm"}),
        &mut robot.selected,
    )
    .await;
    assert_eq!(selected.as_deref(), Some("arm"));
}

async fn a_motion_topic_takes_messages_only_from_the_client_in_control(
    url: &str,
    link: &RobotLink,
    robot: &mut FakeRobot,
) {
    let topic = format!("{PREFIX}/arm/joint_trajectory");
    let trajectory = json!({"joint_names": ["shoulder"], "points": [{"positions": [0.5]}]});
    let advertise =
        json!({"op": "advertise", "topic": topic, "type": "trajectory_msgs/msg/JointTrajectory"});

    let mut anonymous = connect(url).await;
    send(&mut anonymous, advertise.clone()).await;
    send(
        &mut anonymous,
        json!({"op": "publish", "topic": topic, "msg": trajectory}),
    )
    .await;
    assert!(
        next_op(&mut anonymous, "status").await["msg"]
            .as_str()
            .unwrap()
            .contains("take control")
    );

    let mut owner = connect(&format!("{url}?client_id=owner")).await;
    send(&mut owner, advertise).await;
    send(
        &mut owner,
        json!({"op": "publish", "topic": topic, "msg": trajectory}),
    )
    .await;
    assert!(
        next_op(&mut owner, "status").await["msg"]
            .as_str()
            .unwrap()
            .contains("take control")
    );

    link.active_client.send_replace("owner".into());
    let sent = publish_until(&mut owner, &topic, trajectory, &mut robot.trajectories).await;
    assert_eq!(
        sent.map(|t| t.joint_names),
        Some(vec!["shoulder".to_owned()])
    );
}

fn motion_publishing_is_in_the_journal_once_per_answer(path: &Path) {
    let allowed = |line: &Value| line["action"] == "publish" && line["error"] == "";
    let lines = support::journal_lines(path, |lines| lines.iter().any(allowed));
    let published: Vec<_> = lines
        .iter()
        .filter(|line| line["action"] == "publish")
        .map(|line| (line["client"].as_str().unwrap(), line["error"] == ""))
        .collect();
    assert_eq!(published, [("", false), ("owner", false), ("owner", true)]);
}

async fn image_data_reaches_the_client_as_base64_or_raw_bytes_in_cbor(url: &str) {
    let mut socket = connect(url).await;
    let topic = format!("{PREFIX}/camera");
    send(&mut socket, json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "sensor_msgs/msg/CompressedImage"})).await;
    let message = next_op(&mut socket, "publish").await;
    assert_eq!(message["msg"]["format"], "jpeg");
    assert_eq!(message["msg"]["data"], "/9gA");

    let mut binary = connect(url).await;
    send(&mut binary, json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "sensor_msgs/msg/CompressedImage", "compression": "cbor"})).await;
    let frame = timeout(WAIT, async {
        loop {
            if let Some(Ok(Message::Binary(frame))) = binary.next().await {
                return frame;
            }
        }
    })
    .await
    .expect("no binary frame");
    let frame: ciborium::Value = ciborium::from_reader(&frame[..]).unwrap();
    let msg = frame.into_map().unwrap().pop().unwrap().1;
    let data = msg.into_map().unwrap().pop().unwrap();
    assert_eq!(
        data,
        ("data".into(), ciborium::Value::Bytes(vec![0xff, 0xd8, 0]))
    );
}

async fn bridge_subscriptions(publisher: &r2r::Publisher<RosString>, expected: usize) -> usize {
    let mut count = usize::MAX;
    for _ in 0..100 {
        count = publisher.get_inter_process_subscription_count().unwrap();
        if count == expected {
            tokio::time::sleep(Duration::from_millis(300)).await;
            return publisher.get_inter_process_subscription_count().unwrap();
        }
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
    count
}

async fn clients_of_one_topic_share_one_ros_subscription(url: &str, robot: &FakeRobot) {
    let topic = format!("{PREFIX}/shared");
    let name = topic.clone();
    let latched = QosProfile::default().keep_last(1).transient_local();
    let publisher = robot
        .node
        .run(move |node| node.create_publisher::<RosString>(&name, latched))
        .await
        .unwrap()
        .unwrap();
    publisher
        .publish(&RosString {
            data: "once".into(),
        })
        .unwrap();
    let subscribe =
        json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "std_msgs/msg/String"});

    let mut first = connect(url).await;
    send(&mut first, subscribe.clone()).await;
    assert_eq!(next_op(&mut first, "publish").await["msg"]["data"], "once");
    let mut late = connect(url).await;
    send(&mut late, subscribe).await;
    assert_eq!(next_op(&mut late, "publish").await["msg"]["data"], "once");
    assert_eq!(bridge_subscriptions(&publisher, 1).await, 1);

    drop((first, late));
    tokio::time::sleep(Duration::from_millis(300)).await;
    // r2r drops a subscription nobody reads only when its next message arrives.
    publisher
        .publish(&RosString {
            data: "after".into(),
        })
        .unwrap();
    assert_eq!(bridge_subscriptions(&publisher, 0).await, 0);
}

async fn publisher(robot: &FakeRobot, topic: &str, qos: QosProfile) -> r2r::Publisher<RosString> {
    let name = topic.to_owned();
    robot
        .node
        .run(move |node| node.create_publisher::<RosString>(&name, qos))
        .await
        .unwrap()
        .unwrap()
}

async fn received(socket: &mut Socket, count: usize) -> Vec<String> {
    let mut data = Vec::new();
    for _ in 0..count {
        data.push(
            next_op(socket, "publish").await["msg"]["data"]
                .as_str()
                .unwrap()
                .to_owned(),
        );
    }
    data.sort();
    data
}

async fn a_late_client_gets_the_latched_message_of_each_publisher(url: &str, robot: &FakeRobot) {
    let topic = format!("{PREFIX}/statics");
    let latched = QosProfile::default().keep_last(1).transient_local();
    let first = publisher(robot, &topic, latched.clone()).await;
    let second = publisher(robot, &topic, latched).await;
    first
        .publish(&RosString {
            data: "first".into(),
        })
        .unwrap();
    second
        .publish(&RosString {
            data: "second".into(),
        })
        .unwrap();
    let subscribe =
        json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "std_msgs/msg/String"});

    let mut early = connect(url).await;
    send(&mut early, subscribe.clone()).await;
    assert_eq!(received(&mut early, 2).await, ["first", "second"]);
    let mut late = connect(url).await;
    send(&mut late, subscribe).await;
    assert_eq!(received(&mut late, 2).await, ["first", "second"]);
}

async fn a_topic_with_a_volatile_publisher_still_reaches_the_client(url: &str, robot: &FakeRobot) {
    let topic = format!("{PREFIX}/mixed");
    let latched = QosProfile::default().keep_last(1).transient_local();
    let _latched = publisher(robot, &topic, latched).await;
    let volatile = publisher(robot, &topic, QosProfile::default()).await;
    let mut socket = connect(url).await;
    send(
        &mut socket,
        json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "std_msgs/msg/String"}),
    )
    .await;
    tokio::time::sleep(Duration::from_millis(500)).await;
    volatile
        .publish(&RosString {
            data: "volatile".into(),
        })
        .unwrap();
    assert_eq!(
        next_op(&mut socket, "publish").await["msg"]["data"],
        "volatile"
    );
}

async fn nothing_more_arrives(socket: &mut Socket) {
    let next = tokio::time::timeout(Duration::from_millis(300), next_op(socket, "publish")).await;
    assert!(next.is_err(), "unexpected {next:?}");
}

async fn a_throttled_or_unsubscribed_client_gets_only_what_it_asked_for(
    url: &str,
    robot: &FakeRobot,
) {
    let topic = format!("{PREFIX}/paced");
    let paced = publisher(robot, &topic, QosProfile::default()).await;
    let subscribe =
        json!({"op": "subscribe", "id": "s1", "topic": topic, "type": "std_msgs/msg/String"});
    let mut every = connect(url).await;
    send(&mut every, subscribe.clone()).await;
    let mut throttled = connect(url).await;
    let mut slow = subscribe;
    slow["throttle_rate"] = json!(1000);
    send(&mut throttled, slow).await;
    tokio::time::sleep(Duration::from_millis(500)).await;
    let say = |data: String| paced.publish(&RosString { data }).unwrap();
    for n in 0..10 {
        say(format!("m{n}"));
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    assert_eq!(received(&mut every, 10).await.len(), 10);
    assert_eq!(received(&mut throttled, 1).await, ["m0"]);
    nothing_more_arrives(&mut throttled).await;

    send(
        &mut throttled,
        json!({"op": "unsubscribe", "id": "s1", "topic": topic}),
    )
    .await;
    tokio::time::sleep(Duration::from_millis(1100)).await;
    say("after".into());
    assert_eq!(received(&mut every, 1).await, ["after"]);
    nothing_more_arrives(&mut throttled).await;
}

async fn open_sockets_are_counted_until_they_close(url: &str, link: &RobotLink) {
    let mut sockets = link.sockets.subscribe();
    timeout(WAIT, sockets.wait_for(|open| *open == 0))
        .await
        .expect("the sockets of the other checks are still counted")
        .unwrap();
    let socket = connect(url).await;
    timeout(WAIT, sockets.wait_for(|open| *open == 1))
        .await
        .expect("the open socket was not counted")
        .unwrap();
    drop(socket);
    timeout(WAIT, sockets.wait_for(|open| *open == 0))
        .await
        .expect("the closed socket is still counted")
        .unwrap();
}

#[tokio::test(flavor = "multi_thread")]
async fn the_bridge_opens_the_declared_topics_and_gates_motion() {
    let mut robot = spawn_fake_robot(PREFIX);
    let (url, link, api) = spawn_bridge(PREFIX).await;
    let folder = support::journal_folder("motion");
    let journal = folder.join("api.jsonl");
    link.journal.open(journal.clone());
    tokio::time::sleep(Duration::from_millis(500)).await;
    a_latched_topic_published_before_the_client_reaches_it(&url).await;
    an_undeclared_topic_is_refused_with_a_status(&url).await;
    a_declared_topic_relays_what_the_client_publishes(&url, &mut robot).await;
    image_data_reaches_the_client_as_base64_or_raw_bytes_in_cbor(&url).await;
    clients_of_one_topic_share_one_ros_subscription(&url, &robot).await;
    a_late_client_gets_the_latched_message_of_each_publisher(&url, &robot).await;
    a_topic_with_a_volatile_publisher_still_reaches_the_client(&url, &robot).await;
    a_throttled_or_unsubscribed_client_gets_only_what_it_asked_for(&url, &robot).await;
    a_motion_topic_takes_messages_only_from_the_client_in_control(&url, &link, &mut robot).await;
    motion_publishing_is_in_the_journal_once_per_answer(&journal);
    std::fs::remove_dir_all(folder).unwrap();
    open_sockets_are_counted_until_they_close(&url, &link).await;
    api.stop().await;
    robot.node.stop().await;
}
