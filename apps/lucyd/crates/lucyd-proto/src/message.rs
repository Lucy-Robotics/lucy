use serde::{Deserialize, Serialize};

use crate::types::{
    ActiveState, DaemonPhase, DepNode, InstanceInfo, JobKind, ModuleInfo, UnitDetail,
};

pub const PROTO_VERSION: u32 = 2;

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
#[serde(tag = "cmd", rename_all = "snake_case")]
pub enum Command {
    Hello {
        proto: u32,
    },
    List,
    Get {
        unit: String,
    },
    Tree {
        unit: String,
    },
    Start {
        unit: String,
        /// Arguments of the instance, `%1` to `%9` in the template. With a bare template
        /// (`core.rsp@`) lucyd names the instance and tells it in [`Reply::Started`].
        #[serde(default, skip_serializing_if = "Vec::is_empty")]
        args: Vec<String>,
    },
    Stop {
        unit: String,
    },
    Restart {
        unit: String,
    },
    Reload,
    Subscribe,
    /// Running instances with their arguments and allocated ports (multi-robot).
    Instances,
    Shutdown,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct Request {
    pub id: u64,
    #[serde(flatten)]
    pub command: Command,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Reply {
    Hello {
        daemon_version: String,
        proto: u32,
        workspace: String,
        phase: DaemonPhase,
    },
    Modules {
        modules: Vec<ModuleInfo>,
    },
    Unit {
        unit: Box<UnitDetail>,
    },
    Tree {
        root: DepNode,
    },
    Instances {
        instances: Vec<InstanceInfo>,
    },
    /// The start is queued for this unit, whose instance lucyd may have named.
    Started {
        unit: String,
    },
    Done,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
#[serde(tag = "event", rename_all = "snake_case")]
pub enum Event {
    State {
        unit: String,
        state: ActiveState,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        job: Option<JobKind>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        reason: Option<String>,
    },
    Reloaded,
    ShuttingDown,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ServerMessage {
    Response {
        id: u64,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        reply: Option<Reply>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        error: Option<String>,
    },
    Event {
        #[serde(flatten)]
        event: Event,
    },
}

impl ServerMessage {
    pub fn response(id: u64, result: Result<Reply, String>) -> Self {
        match result {
            Ok(reply) => ServerMessage::Response {
                id,
                reply: Some(reply),
                error: None,
            },
            Err(error) => ServerMessage::Response {
                id,
                reply: None,
                error: Some(error),
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn request_flattens_the_command_next_to_its_id() {
        let request = Request {
            id: 7,
            command: Command::Start {
                unit: "core.rsp@arm".into(),
                args: vec![],
            },
        };
        let line = serde_json::to_string(&request).unwrap();
        assert_eq!(line, r#"{"id":7,"cmd":"start","unit":"core.rsp@arm"}"#);
        assert_eq!(serde_json::from_str::<Request>(&line).unwrap(), request);
    }

    #[test]
    fn error_response_carries_no_reply() {
        let line = serde_json::to_string(&ServerMessage::response(3, Err("nope".into()))).unwrap();
        assert_eq!(line, r#"{"type":"response","id":3,"error":"nope"}"#);
    }

    #[test]
    fn state_event_round_trips() {
        let message = ServerMessage::Event {
            event: Event::State {
                unit: "core.api".into(),
                state: ActiveState::Activating,
                job: Some(JobKind::Start),
                reason: None,
            },
        };
        let line = serde_json::to_string(&message).unwrap();
        assert_eq!(
            line,
            r#"{"type":"event","event":"state","unit":"core.api","state":"activating","job":"start"}"#
        );
        assert_eq!(
            serde_json::from_str::<ServerMessage>(&line).unwrap(),
            message
        );
    }
}
