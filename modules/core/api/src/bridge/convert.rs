use std::sync::Arc;

use r2r::WrappedNativeMsgUntyped;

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
    let mut native = WrappedNativeMsgUntyped::new_from(msg_type).ok()?;
    native.from_serialized_bytes(raw).ok()?;
    let mut msg = native.to_json().ok()?;
    bytes::bytes_to_base64(msg_type, &mut msg);
    Some(protocol::publish(topic, msg).into())
}
