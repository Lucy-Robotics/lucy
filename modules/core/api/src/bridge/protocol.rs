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
