use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use ciborium::Value as Cbor;
use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Debug, PartialEq, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case")]
pub enum ClientOp {
    Subscribe {
        #[serde(default)]
        id: Option<String>,
        topic: String,
        #[serde(rename = "type", default)]
        msg_type: String,
        #[serde(default)]
        throttle_rate: u64,
        #[serde(default)]
        compression: Option<String>,
        #[serde(default)]
        qos: Option<QosRequest>,
    },
    Unsubscribe {
        #[serde(default)]
        id: Option<String>,
        topic: String,
    },
    Advertise {
        topic: String,
        #[serde(rename = "type")]
        msg_type: String,
        #[serde(default)]
        latch: bool,
    },
    Unadvertise {
        topic: String,
    },
    Publish {
        topic: String,
        msg: Value,
    },
    CallService {
        #[serde(default)]
        id: Option<String>,
        service: String,
        #[serde(rename = "type", default)]
        srv_type: String,
        #[serde(default)]
        args: Value,
        #[serde(default)]
        timeout: Option<f64>,
    },
    SendActionGoal {
        #[serde(default)]
        id: Option<String>,
        action: String,
        action_type: String,
        #[serde(default)]
        args: Value,
        #[serde(default)]
        feedback: bool,
    },
    CancelActionGoal {
        id: String,
        action: String,
    },
}

#[derive(Debug, Default, Clone, PartialEq, Eq, Deserialize)]
pub struct QosRequest {
    #[serde(default)]
    pub durability: Option<String>,
    #[serde(default)]
    pub reliability: Option<String>,
    #[serde(default)]
    pub depth: Option<usize>,
}

pub fn parse(text: &str) -> Result<ClientOp, String> {
    serde_json::from_str(text).map_err(|e| format!("unsupported message: {e}"))
}

pub fn full_type(name: &str, kind: &str) -> String {
    match name.split('/').collect::<Vec<_>>().as_slice() {
        [package, interface] => format!("{package}/{kind}/{interface}"),
        _ => name.to_owned(),
    }
}

pub fn publish(topic: &str, msg: Value) -> String {
    json!({ "op": "publish", "topic": topic, "msg": msg }).to_string()
}

// The base64 text goes straight into the frame: serde_json would copy it once more and scan it for escapes.
pub fn publish_with_base64(topic: &str, rest: &Value, field: &str, bytes: &[u8]) -> String {
    let rest = rest.to_string();
    let mut frame = String::with_capacity(rest.len() + bytes.len() / 3 * 4 + topic.len() + 64);
    frame.push_str(r#"{"op":"publish","topic":"#);
    frame.push_str(&Value::from(topic).to_string());
    frame.push_str(r#","msg":{"#);
    frame.push_str(&Value::from(field).to_string());
    frame.push_str(r#":""#);
    STANDARD.encode_string(bytes, &mut frame);
    frame.push('"');
    match rest.strip_prefix('{') {
        Some("}") | None => frame.push('}'),
        Some(fields) => {
            frame.push(',');
            frame.push_str(fields);
        }
    }
    frame.push('}');
    frame
}

pub fn publish_cbor(topic: &str, msg: &Value, bytes: Option<(&str, Vec<u8>)>) -> Option<Vec<u8>> {
    let mut fields = Cbor::serialized(msg).ok()?.into_map().ok()?;
    fields.extend(bytes.map(|(field, bytes)| (field.into(), Cbor::Bytes(bytes))));
    let publish = Cbor::Map(vec![
        ("op".into(), "publish".into()),
        ("topic".into(), topic.into()),
        ("msg".into(), Cbor::Map(fields)),
    ]);
    let mut frame = Vec::new();
    ciborium::into_writer(&publish, &mut frame).ok()?;
    Some(frame)
}

pub fn service_response(id: Option<&str>, service: &str, answer: Result<Value, String>) -> String {
    let (result, values) = outcome(answer);
    let reply =
        json!({ "op": "service_response", "service": service, "values": values, "result": result });
    with_id(reply, id)
}

pub fn action_feedback(id: Option<&str>, action: &str, values: Value) -> String {
    with_id(
        json!({ "op": "action_feedback", "action": action, "values": values }),
        id,
    )
}

pub fn action_result(
    id: Option<&str>,
    action: &str,
    status: i8,
    answer: Result<Value, String>,
) -> String {
    let (result, values) = outcome(answer);
    let reply = json!({
        "op": "action_result", "action": action, "values": values, "status": status, "result": result
    });
    with_id(reply, id)
}

fn outcome(answer: Result<Value, String>) -> (bool, Value) {
    match answer {
        Ok(values) => (true, values),
        Err(message) => (false, Value::String(message)),
    }
}

fn with_id(mut reply: Value, id: Option<&str>) -> String {
    if let Some(id) = id {
        reply["id"] = json!(id);
    }
    reply.to_string()
}

pub fn error(message: &str) -> String {
    json!({ "op": "status", "level": "error", "msg": message }).to_string()
}
