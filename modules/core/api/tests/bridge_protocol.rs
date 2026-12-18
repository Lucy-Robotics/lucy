use lucy_api::bridge::bytes::{base64_to_bytes, bytes_to_base64};
use lucy_api::bridge::protocol::{ClientOp, QosRequest, full_type, parse};
use serde_json::json;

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
            qos: None,
        }
    );
}

#[test]
fn a_latched_subscribe_carries_its_qos() {
    let op = parse(
        r#"{"op":"subscribe","id":"s1","topic":"/lucy/robots","type":"std_msgs/msg/String",
            "qos":{"durability":"transient_local","reliability":"reliable","depth":1}}"#,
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
