use axum::extract::ws::Utf8Bytes;
use r2r::sensor_msgs::msg::{CompressedImage, Image, PointCloud2};
use r2r::std_msgs::msg::UInt8MultiArray;
use r2r::{WrappedNativeMsgUntyped, WrappedTypesupport};
use serde::Serialize;
use serde_json::Value;

use super::{bytes, protocol};

const CONVERT_INLINE_BYTES: usize = 64 << 10;

pub async fn publish_message(topic: &str, msg_type: &str, raw: Vec<u8>) -> Option<Utf8Bytes> {
    if raw.len() < CONVERT_INLINE_BYTES {
        return to_publish(topic, msg_type, &raw);
    }
    let (topic, msg_type) = (topic.to_owned(), msg_type.to_owned());
    tokio::task::spawn_blocking(move || to_publish(&topic, &msg_type, &raw))
        .await
        .ok()
        .flatten()
}

fn to_publish(topic: &str, msg_type: &str, raw: &[u8]) -> Option<Utf8Bytes> {
    let text = match msg_type {
        "sensor_msgs/msg/CompressedImage" => {
            with_base64_data::<CompressedImage>(topic, raw, |m| &mut m.data)
        }
        "sensor_msgs/msg/Image" => with_base64_data::<Image>(topic, raw, |m| &mut m.data),
        "sensor_msgs/msg/PointCloud2" => {
            with_base64_data::<PointCloud2>(topic, raw, |m| &mut m.data)
        }
        "std_msgs/msg/UInt8MultiArray" => {
            with_base64_data::<UInt8MultiArray>(topic, raw, |m| &mut m.data)
        }
        _ => untyped_json(msg_type, raw).map(|msg| protocol::publish(topic, msg)),
    }?;
    Some(text.into())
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
    topic: &str,
    raw: &[u8],
    data: fn(&mut T) -> &mut Vec<u8>,
) -> Option<String> {
    let mut msg = T::from_serialized_bytes(raw).ok()?;
    let bytes = std::mem::take(data(&mut msg));
    let mut rest = serde_json::to_value(&msg).ok()?;
    rest.as_object_mut()?.remove("data");
    Some(protocol::publish_with_base64(topic, &rest, "data", &bytes))
}
