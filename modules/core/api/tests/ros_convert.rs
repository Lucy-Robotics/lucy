#![cfg(feature = "ros")]

use lucy_api::bridge::convert::{publish_message, untyped_json};
use r2r::WrappedTypesupport;
use r2r::sensor_msgs::msg::{CompressedImage, Image, PointCloud2, PointField};
use r2r::std_msgs::msg::UInt8MultiArray;
use serde_json::Value;

async fn published(msg_type: &str, raw: Vec<u8>) -> Value {
    let text = publish_message("/t", msg_type, raw)
        .await
        .expect("converted");
    let mut frame: Value = serde_json::from_str(&text).unwrap();
    frame["msg"].take()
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
        let msg = assert_same_as_untyped(msg_type, raw).await;
        assert_eq!(msg["data"], "AID/", "{msg_type}");
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_cloud_too_big_to_convert_inline_publishes_the_same_json() {
    let raw = cloud(vec![7; 100 << 10]).to_serialized_bytes().unwrap();
    assert_same_as_untyped("sensor_msgs/msg/PointCloud2", raw).await;
}
