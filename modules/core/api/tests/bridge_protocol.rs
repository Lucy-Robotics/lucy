use lucy_api::bridge::bytes::{base64_to_bytes, bytes_to_base64};
use lucy_api::bridge::protocol::{
    ClientOp, QosRequest, action_feedback, action_result, full_type, parse, publish,
    publish_with_base64, service_response,
};
use lucy_api::bridge::rosapi::full_names;
use serde_json::{Value, json};

#[test]
fn a_roslib_subscribe_parses_with_its_extra_fields() {
    let op = parse(
        r#"{"op":"subscribe","id":"subscribe:/joint_states:1","type":"sensor_msgs/msg/JointState",
            "topic":"/joint_states","compression":"none","throttle_rate":33,"queue_length":1}"#,
    )
    .unwrap();
    assert_eq!(
        op,
        ClientOp::Subscribe {
            id: Some("subscribe:/joint_states:1".into()),
            topic: "/joint_states".into(),
            msg_type: "sensor_msgs/msg/JointState".into(),
            throttle_rate: 33,
            compression: Some("none".into()),
            qos: None,
        }
    );
}

#[test]
fn a_latched_subscribe_carries_its_qos() {
    let op = parse(
        r#"{"op":"subscribe","id":"s1","topic":"/lucy/robots","type":"std_msgs/msg/String",
            "compression":null,"qos":{"durability":"transient_local","reliability":"reliable","depth":1}}"#,
    )
    .unwrap();
    let ClientOp::Subscribe { qos, .. } = op else {
        panic!("not a subscribe: {op:?}")
    };
    assert_eq!(
        qos,
        Some(QosRequest {
            durability: Some("transient_local".into()),
            reliability: Some("reliable".into()),
            depth: Some(1),
        })
    );
}

#[test]
fn a_roslib_advertise_and_publish_parse() {
    let advertise = r#"{"op":"advertise","id":"advertise:/a:2","type":"std_msgs/String","topic":"/a",
        "latch":true,"queue_size":100}"#;
    assert_eq!(
        parse(advertise).unwrap(),
        ClientOp::Advertise {
            topic: "/a".into(),
            msg_type: "std_msgs/String".into(),
            latch: true,
        }
    );
    let publish =
        r#"{"op":"publish","id":"publish:/a:3","topic":"/a","msg":{"data":"hi"},"latch":false}"#;
    assert_eq!(
        parse(publish).unwrap(),
        ClientOp::Publish {
            topic: "/a".into(),
            msg: json!({"data": "hi"}),
        }
    );
}

#[test]
fn an_unknown_op_is_an_error_saying_so() {
    let error = parse(r#"{"op":"set_level","level":"info"}"#).unwrap_err();
    assert!(error.starts_with("unsupported message"), "{error}");
}

#[test]
fn a_short_type_name_gains_its_kind() {
    assert_eq!(full_type("std_msgs/String", "msg"), "std_msgs/msg/String");
    assert_eq!(
        full_type("std_msgs/msg/String", "msg"),
        "std_msgs/msg/String"
    );
    assert_eq!(full_type("rosapi/Nodes", "srv"), "rosapi/srv/Nodes");
}

#[test]
fn image_bytes_travel_base64_both_ways() {
    let image = "sensor_msgs/msg/CompressedImage";
    let mut msg = json!({"format": "jpeg", "data": [255, 216, 0]});
    bytes_to_base64(image, &mut msg);
    assert_eq!(msg["data"], "/9gA");
    base64_to_bytes(image, &mut msg);
    assert_eq!(msg["data"], json!([255, 216, 0]));
}

#[test]
fn other_number_arrays_stay_numbers() {
    let mut msg = json!({"data": [1, 2, 3]});
    bytes_to_base64("std_msgs/msg/Float64MultiArray", &mut msg);
    assert_eq!(msg["data"], json!([1, 2, 3]));
}

#[test]
fn a_roslib_service_call_and_an_action_goal_parse() {
    let call = parse(
        r#"{"op":"call_service","id":"call_service:/lucy/control:4","service":"/lucy/control",
            "type":"lucy_msgs/srv/ClientControl","args":{"client_id":"a","acquire":true},"timeout":3.0}"#,
    )
    .unwrap();
    assert_eq!(
        call,
        ClientOp::CallService {
            id: Some("call_service:/lucy/control:4".into()),
            service: "/lucy/control".into(),
            srv_type: "lucy_msgs/srv/ClientControl".into(),
            args: json!({"client_id": "a", "acquire": true}),
            timeout: Some(3.0),
        }
    );
    let goal = parse(
        r#"{"op":"send_action_goal","id":"g1","action":"/configure_pipeline",
            "action_type":"lucy_msgs/action/ConfigurePipeline","feedback":true,"args":{"dry_run":true}}"#,
    )
    .unwrap();
    assert_eq!(
        goal,
        ClientOp::SendActionGoal {
            id: Some("g1".into()),
            action: "/configure_pipeline".into(),
            action_type: "lucy_msgs/action/ConfigurePipeline".into(),
            args: json!({"dry_run": true}),
            feedback: true,
        }
    );
    assert_eq!(
        parse(r#"{"op":"cancel_action_goal","id":"g1","action":"/configure_pipeline"}"#).unwrap(),
        ClientOp::CancelActionGoal {
            id: "g1".into(),
            action: "/configure_pipeline".into()
        }
    );
}

#[test]
fn replies_take_the_roslib_shapes() {
    let answered: Value =
        serde_json::from_str(&service_response(Some("c1"), "/a", Ok(json!({"value": 1})))).unwrap();
    assert_eq!(
        answered,
        json!({"op": "service_response", "id": "c1", "service": "/a", "values": {"value": 1}, "result": true})
    );
    let refused: Value =
        serde_json::from_str(&service_response(None, "/a", Err("no".into()))).unwrap();
    assert_eq!(refused["result"], false);
    assert_eq!(refused["values"], "no");
    assert!(refused.get("id").is_none());
    let done: Value = serde_json::from_str(&action_result(
        Some("g1"),
        "/b",
        4,
        Ok(json!({"success": true})),
    ))
    .unwrap();
    assert_eq!(done["status"], 4);
    assert_eq!(done["result"], true);
    let feedback: Value = serde_json::from_str(&action_feedback(
        Some("g1"),
        "/b",
        json!({"phase": "flash"}),
    ))
    .unwrap();
    assert_eq!(feedback["values"]["phase"], "flash");
}

#[test]
fn node_names_join_their_namespace() {
    let names = full_names([
        ("/".to_owned(), "lucy_api".to_owned()),
        ("/arm".to_owned(), "driver".to_owned()),
        ("/".to_owned(), "lucy_api".to_owned()),
    ]);
    assert_eq!(names, ["/arm/driver", "/lucy_api"]);
}

#[test]
fn point_cloud_bytes_travel_base64() {
    let mut msg = json!({"height": 1, "data": [0, 128, 255]});
    bytes_to_base64("sensor_msgs/msg/PointCloud2", &mut msg);
    assert_eq!(msg["data"], "AID/");
}

#[test]
fn a_frame_written_with_its_base64_field_is_the_publish_frame() {
    let parse = |text: String| serde_json::from_str::<Value>(&text).unwrap();
    for rest in [json!({}), json!({"height": 1, "format": "a\"b"})] {
        let mut msg = rest.clone();
        msg["data"] = json!("AID/");
        assert_eq!(
            parse(publish_with_base64("/t\"x", &rest, "data", &[0, 128, 255])),
            parse(publish("/t\"x", msg))
        );
    }
}
