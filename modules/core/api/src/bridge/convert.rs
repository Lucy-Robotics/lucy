use std::sync::Arc;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use r2r::sensor_msgs::msg::{CompressedImage, Image, PointCloud2};
use r2r::std_msgs::msg::UInt8MultiArray;
use r2r::{WrappedNativeMsgUntyped, WrappedTypesupport};
use serde::Serialize;
use serde_json::Value;

use super::{bytes, protocol};

const CONVERT_INLINE_BYTES: usize = 64 << 10;

pub async fn publish_message(topic: &str, msg_type: &str, raw: Vec<u8>) -> Option<Arc<str>> {
    if raw.len() < CONVERT_INLINE_BYTES {
        return to_publish(topic, msg_type, &raw);
    }
    let (topic, msg_type) = (topic.to_owned(), msg_type.to_owned());
    tokio::task::spawn_blocking(move || to_publish(&topic, &msg_type, &raw))
        .await
        .ok()
        .flatten()
}

fn to_publish(topic: &str, msg_type: &str, raw: &[u8]) -> Option<Arc<str>> {
    let msg = match msg_type {
        "sensor_msgs/msg/CompressedImage" => {
            with_base64_data::<CompressedImage>(raw, |m| &mut m.data)
        }
        "sensor_msgs/msg/Image" => with_base64_data::<Image>(raw, |m| &mut m.data),
        "sensor_msgs/msg/PointCloud2" => with_base64_data::<PointCloud2>(raw, |m| &mut m.data),
        "std_msgs/msg/UInt8MultiArray" => with_base64_data::<UInt8MultiArray>(raw, |m| &mut m.data),
        _ => untyped_json(msg_type, raw),
    }?;
    Some(protocol::publish(topic, msg).into())
}

pub fn untyped_json(msg_type: &str, raw: &[u8]) -> Option<Value> {
    let mut native = WrappedNativeMsgUntyped::new_from(msg_type).ok()?;
    native.from_serialized_bytes(raw).ok()?;
    let mut msg = native.to_json().ok()?;
    bytes::bytes_to_base64(msg_type, &mut msg);
    Some(msg)
}

// A byte array as a JSON array costs about 32 bytes a byte, so encode it before it becomes one.
fn with_base64_data<T: WrappedTypesupport + Serialize>(
    raw: &[u8],
    data: fn(&mut T) -> &mut Vec<u8>,
) -> Option<Value> {
    let mut msg = T::from_serialized_bytes(raw).ok()?;
    let bytes = std::mem::take(data(&mut msg));
    let mut json = serde_json::to_value(&msg).ok()?;
    json["data"] = Value::String(STANDARD.encode(bytes));
    Some(json)
}
