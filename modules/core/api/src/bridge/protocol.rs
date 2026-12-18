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

pub fn error(message: &str) -> String {
    json!({ "op": "status", "level": "error", "msg": message }).to_string()
}
