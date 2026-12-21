use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use serde_json::Value;

const BYTE_FIELDS: &[(&str, &str)] = &[
    ("sensor_msgs/msg/CompressedImage", "data"),
    ("sensor_msgs/msg/Image", "data"),
    ("sensor_msgs/msg/PointCloud2", "data"),
    ("std_msgs/msg/UInt8MultiArray", "data"),
];

pub fn bytes_to_base64(msg_type: &str, msg: &mut Value) {
    for slot in byte_fields(msg_type, msg) {
        let bytes = slot.as_array().and_then(|items| {
            items
                .iter()
                .map(|item| item.as_u64().and_then(|n| u8::try_from(n).ok()))
                .collect::<Option<Vec<u8>>>()
        });
        if let Some(bytes) = bytes {
            *slot = Value::String(STANDARD.encode(bytes));
        }
    }
}

pub fn base64_to_bytes(msg_type: &str, msg: &mut Value) {
    for slot in byte_fields(msg_type, msg) {
        if let Some(bytes) = slot.as_str().and_then(|text| STANDARD.decode(text).ok()) {
            *slot = Value::from(bytes);
        }
    }
}

fn byte_fields<'a>(msg_type: &str, msg: &'a mut Value) -> Vec<&'a mut Value> {
    let Some(object) = msg.as_object_mut() else {
        return Vec::new();
    };
    let names: Vec<&str> = BYTE_FIELDS
        .iter()
        .filter(|(ty, _)| *ty == msg_type)
        .map(|(_, field)| *field)
        .collect();
    object
        .iter_mut()
        .filter(|(name, _)| names.contains(&name.as_str()))
        .map(|(_, value)| value)
        .collect()
}
