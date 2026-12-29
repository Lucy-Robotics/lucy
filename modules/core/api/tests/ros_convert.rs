#![cfg(feature = "ros")]

use axum::extract::ws::Message;
use ciborium::Value as Cbor;
use lucy_api::bridge::convert::{publish_message, untyped_json};
use r2r::WrappedTypesupport;
use r2r::sensor_msgs::msg::{CompressedImage, Image, PointCloud2, PointField};
use r2r::std_msgs::msg::{String as RosString, UInt8MultiArray};
use serde_json::Value;

async fn published(msg_type: &str, raw: Vec<u8>) -> Value {
    let message = publish_message("/t", msg_type, raw, false)
        .await
        .expect("converted");
    let mut frame: Value = serde_json::from_str(message.to_text().unwrap()).unwrap();
    frame["msg"].take()
}

async fn published_cbor(msg_type: &str, raw: Vec<u8>) -> Vec<(Cbor, Cbor)> {
    let message = publish_message("/t", msg_type, raw, true)
        .await
        .expect("converted");
    let Message::Binary(frame) = message else {
        panic!("not a binary frame: {message:?}")
    };
    let frame: Cbor = ciborium::from_reader(&frame[..]).unwrap();
    let mut entries = frame.into_map().unwrap();
    let msg = entries.pop().unwrap().1;
    assert_eq!(
        entries,
        [
            ("op".into(), "publish".into()),
            ("topic".into(), "/t".into())
        ]
    );
    msg.into_map().unwrap()
}

async fn assert_cbor_has_raw_data(msg_type: &str, raw: Vec<u8>, data: &[u8]) {
    let mut rest = untyped_json(msg_type, &raw).expect("untyped");
    rest.as_object_mut().unwrap().remove("data");
    let mut fields = published_cbor(msg_type, raw).await;
    let sent = fields.pop().unwrap();
    assert_eq!(
        sent,
        ("data".into(), Cbor::Bytes(data.to_vec())),
        "{msg_type}"
    );
    let fields: Value = Cbor::Map(fields).deserialized().unwrap();
    assert_eq!(fields, rest, "{msg_type}");
}

async fn assert_same_as_untyped(msg_type: &str, raw: Vec<u8>) -> Value {
    let expected = untyped_json(msg_type, &raw).expect("untyped");
    let msg = published(msg_type, raw).await;
    assert_eq!(msg, expected, "{msg_type}");
    msg
}

fn cloud(data: Vec<u8>) -> PointCloud2 {
    PointCloud2 {
        height: 1,
        width: 1,
        fields: vec![PointField {
            name: "x".into(),
            offset: 0,
            datatype: 7,
            count: 1,
        }],
        point_step: 3,
        row_step: 3,
        is_dense: true,
        data,
        ..Default::default()
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn byte_messages_publish_the_same_json_as_any_other_type() {
    let data = vec![0u8, 128, 255];
    let image = Image {
        height: 1,
        width: 1,
        encoding: "rgb8".into(),
        step: 3,
        data: data.clone(),
        ..Default::default()
    };
    let compressed = CompressedImage {
        format: "jpeg".into(),
        data: data.clone(),
        ..Default::default()
    };
    let array = UInt8MultiArray {
        data: data.clone(),
        ..Default::default()
    };
    let cases = [
        (
            "sensor_msgs/msg/Image",
            image.to_serialized_bytes().unwrap(),
        ),
        (
            "sensor_msgs/msg/CompressedImage",
            compressed.to_serialized_bytes().unwrap(),
        ),
        (
            "sensor_msgs/msg/PointCloud2",
            cloud(data).to_serialized_bytes().unwrap(),
        ),
        (
            "std_msgs/msg/UInt8MultiArray",
            array.to_serialized_bytes().unwrap(),
        ),
    ];
    for (msg_type, raw) in cases {
        assert_cbor_has_raw_data(msg_type, raw.clone(), &[0, 128, 255]).await;
        let msg = assert_same_as_untyped(msg_type, raw).await;
        assert_eq!(msg["data"], "AID/", "{msg_type}");
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_cloud_too_big_to_convert_inline_publishes_the_same_json() {
    let raw = cloud(vec![7; 100 << 10]).to_serialized_bytes().unwrap();
    assert_same_as_untyped("sensor_msgs/msg/PointCloud2", raw).await;
}

#[tokio::test(flavor = "multi_thread")]
async fn a_message_without_bytes_keeps_its_fields_in_cbor() {
    let text = RosString { data: "hi".into() };
    let raw = text.to_serialized_bytes().unwrap();
    let fields = published_cbor("std_msgs/msg/String", raw).await;
    assert_eq!(fields, [("data".into(), "hi".into())]);
}
