use axum::extract::ws::Message;
use r2r::sensor_msgs::msg::{CompressedImage, Image, PointCloud2};
use r2r::std_msgs::msg::UInt8MultiArray;
use r2r::{WrappedNativeMsgUntyped, WrappedTypesupport};
use serde::Serialize;
use serde_json::Value;

use super::{bytes, protocol};

const CONVERT_INLINE_BYTES: usize = 64 << 10;

pub async fn publish_message(
    topic: &str,
    msg_type: &str,
    raw: Vec<u8>,
    cbor: bool,
) -> Option<Message> {
    if raw.len() < CONVERT_INLINE_BYTES {
        return to_publish(topic, msg_type, &raw, cbor);
    }
    let (topic, msg_type) = (topic.to_owned(), msg_type.to_owned());
    tokio::task::spawn_blocking(move || to_publish(&topic, &msg_type, &raw, cbor))
        .await
        .ok()
        .flatten()
}

fn to_publish(topic: &str, msg_type: &str, raw: &[u8], cbor: bool) -> Option<Message> {
    match msg_type {
        "sensor_msgs/msg/CompressedImage" => {
            with_byte_data::<CompressedImage>(topic, raw, cbor, |m| &mut m.data)
        }
        "sensor_msgs/msg/Image" => with_byte_data::<Image>(topic, raw, cbor, |m| &mut m.data),
        "sensor_msgs/msg/PointCloud2" => {
            with_byte_data::<PointCloud2>(topic, raw, cbor, |m| &mut m.data)
        }
        "std_msgs/msg/UInt8MultiArray" => {
            with_byte_data::<UInt8MultiArray>(topic, raw, cbor, |m| &mut m.data)
        }
        _ => {
            let msg = untyped_json(msg_type, raw)?;
            match cbor {
                true => protocol::publish_cbor(topic, &msg, None).map(Message::from),
                false => Some(protocol::publish(topic, msg).into()),
            }
        }
    }
}

pub fn untyped_json(msg_type: &str, raw: &[u8]) -> Option<Value> {
    let mut native = WrappedNativeMsgUntyped::new_from(msg_type).ok()?;
    native.from_serialized_bytes(raw).ok()?;
    let mut msg = native.to_json().ok()?;
    bytes::bytes_to_base64(msg_type, &mut msg);
    Some(msg)
}

// A byte array as a JSON array costs about 32 bytes a byte, so take it out before it becomes one.
fn with_byte_data<T: WrappedTypesupport + Serialize>(
    topic: &str,
    raw: &[u8],
    cbor: bool,
    data: fn(&mut T) -> &mut Vec<u8>,
) -> Option<Message> {
    let mut msg = T::from_serialized_bytes(raw).ok()?;
    let bytes = std::mem::take(data(&mut msg));
    let mut rest = serde_json::to_value(&msg).ok()?;
    rest.as_object_mut()?.remove("data");
    match cbor {
        true => protocol::publish_cbor(topic, &rest, Some(("data", bytes))).map(Message::from),
        false => Some(protocol::publish_with_base64(topic, &rest, "data", &bytes).into()),
    }
}
