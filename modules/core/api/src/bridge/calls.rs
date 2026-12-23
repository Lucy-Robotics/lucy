use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use futures_util::StreamExt;
use parking_lot::Mutex;
use r2r::{ActionClientGoalUntyped, ClientUntyped, Node};
use serde_json::{Value, json};
use tokio::sync::mpsc;
use tokio::time::{Instant, timeout, timeout_at};

use super::clients::Clients;
use super::protocol;
use super::rosapi;
use crate::journal::{Caller, Journal};
use crate::ros_node::{NODE_GONE, NodeHandle};
use crate::routes::RouteTable;

const DEFAULT_CALL_TIMEOUT: Duration = Duration::from_secs(120);
/// How long a call waits for its service to show up, as while the stack is still starting.
const SERVICE_DISCOVERY_TIMEOUT: Duration = Duration::from_secs(15);
const GOAL_ANSWER_TIMEOUT: Duration = Duration::from_secs(10);
const STATUS_UNKNOWN: i8 = 0;

type Goals = Arc<Mutex<HashMap<String, ActionClientGoalUntyped>>>;

pub struct Calls {
    node: NodeHandle,
    routes: Arc<RouteTable>,
    out: mpsc::Sender<String>,
    clients: Arc<Clients>,
    journal: Journal,
    caller: Caller,
    goals: Goals,
}

impl Calls {
    pub fn new(
        node: NodeHandle,
        routes: Arc<RouteTable>,
        clients: Arc<Clients>,
        out: mpsc::Sender<String>,
        journal: Journal,
        caller: Caller,
    ) -> Self {
        Self {
            node,
            routes,
            out,
            clients,
            journal,
            caller,
            goals: Goals::default(),
        }
    }

    pub async fn call_service(
        &self,
        id: Option<String>,
        service: String,
        srv_type: String,
        args: Value,
        timeout_s: Option<f64>,
    ) {
        let started = self.start_call(&service, &srv_type, args).await;
        let journaled = !matches!(
            service.as_str(),
            rosapi::NODES | rosapi::PUBLISHERS | rosapi::TOPICS_FOR_TYPE
        );
        if journaled {
            let error = started.as_ref().err().map_or("", String::as_str);
            self.journal.record(&self.caller, "call", &service, error);
        }
        let call = match started {
            Ok(call) => call,
            Err(message) => {
                let reply = protocol::service_response(id.as_deref(), &service, Err(message));
                let _ = self.out.send(reply).await;
                return;
            }
        };
        let wait = timeout_s
            .filter(|s| *s > 0.0)
            .map_or(DEFAULT_CALL_TIMEOUT, Duration::from_secs_f64);
        let out = self.out.clone();
        let (journal, caller) = (self.journal.clone(), self.caller.clone());
        tokio::spawn(async move {
            let answer = match call {
                Call::Answered(values) => Ok(values),
                Call::Request(client, args) => request(&client, &service, args, wait).await,
            };
            if let Err(error) = &answer
                && journaled
            {
                journal.record(&caller, "call_failed", &service, error);
            }
            let _ = out
                .send(protocol::service_response(id.as_deref(), &service, answer))
                .await;
        });
    }

    async fn start_call(&self, service: &str, srv_type: &str, args: Value) -> Result<Call, String> {
        if !self.routes.declares_service(service) {
            return Err(format!("{service} is not open"));
        }
        if let Some(answer) = self.rosapi(service, &args).await {
            return answer.map(Call::Answered);
        }
        let srv_type = protocol::full_type(srv_type, "srv");
        if self.routes.service(service, &srv_type).is_none() {
            return Err(format!("{service} ({srv_type}) is not open"));
        }
        let client = self.clients.service(service, &srv_type).await?;
        Ok(Call::Request(client, args))
    }

    async fn rosapi(&self, service: &str, args: &Value) -> Option<Result<Value, String>> {
        if service == rosapi::TOPICS_FOR_TYPE {
            return Some(self.topics_for_type(args).await);
        }
        let topics: Option<Vec<String>> = match service {
            rosapi::NODES => None,
            rosapi::PUBLISHERS => Some(vec![args["topic"].as_str().unwrap_or_default().to_owned()]),
            _ => return None,
        };
        let endpoints = self
            .node
            .run(move |node| {
                let topics = match topics {
                    Some(topics) => topics,
                    None => node.get_topic_names_and_types()?.into_keys().collect(),
                };
                let mut endpoints = Vec::new();
                for topic in topics {
                    endpoints.extend(node.get_publishers_info_by_topic(&topic, false)?);
                }
                Ok::<_, r2r::Error>(endpoints)
            })
            .await
            .ok_or_else(|| NODE_GONE.to_owned())
            .and_then(|found| found.map_err(|e| e.to_string()));
        Some(endpoints.map(|endpoints| {
            let names = rosapi::full_names(
                endpoints
                    .into_iter()
                    .map(|e| (e.node_namespace, e.node_name)),
            );
            match service {
                rosapi::NODES => json!({ "nodes": names }),
                _ => json!({ "publishers": names }),
            }
        }))
    }

    async fn topics_for_type(&self, args: &Value) -> Result<Value, String> {
        let wanted = protocol::full_type(args["type"].as_str().unwrap_or_default(), "msg");
        let types = self
            .node
            .run(|node| node.get_topic_names_and_types())
            .await
            .ok_or_else(|| NODE_GONE.to_owned())?
            .map_err(|e| e.to_string())?;
        let mut topics: Vec<String> = types
            .into_iter()
            .filter(|(_, types)| types.contains(&wanted))
            .map(|(topic, _)| topic)
            .collect();
        topics.sort();
        Ok(json!({ "topics": topics }))
    }

    pub async fn send_goal(
        &self,
        id: Option<String>,
        action: String,
        action_type: String,
        args: Value,
        feedback: bool,
    ) {
        let pending = self
            .goal_client(&action, &action_type)
            .await
            .and_then(|client| client.send_goal_request(args).map_err(|e| e.to_string()));
        let error = pending.as_ref().err().map_or("", String::as_str);
        self.journal.record(&self.caller, "goal", &action, error);
        let pending = match pending {
            Ok(pending) => pending,
            Err(message) => {
                let reply =
                    protocol::action_result(id.as_deref(), &action, STATUS_UNKNOWN, Err(message));
                let _ = self.out.send(reply).await;
                return;
            }
        };
        let out = self.out.clone();
        let goals = self.goals.clone();
        let (journal, caller) = (self.journal.clone(), self.caller.clone());
        tokio::spawn(async move {
            let reply =
                |status, answer| protocol::action_result(id.as_deref(), &action, status, answer);
            let accepted = match timeout(GOAL_ANSWER_TIMEOUT, pending).await {
                Ok(Ok(accepted)) => Ok(accepted),
                Ok(Err(e)) => Err(format!("goal refused: {e}")),
                Err(_) => Err(format!("{action} did not answer the goal")),
            };
            let (goal, result, mut feedback_stream) = match accepted {
                Ok(accepted) => accepted,
                Err(message) => {
                    journal.record(&caller, "goal_failed", &action, &message);
                    let _ = out.send(reply(STATUS_UNKNOWN, Err(message))).await;
                    return;
                }
            };
            if let Some(id) = &id {
                goals.lock().insert(id.clone(), goal);
            }
            tokio::pin!(result);
            let (status, values) = loop {
                tokio::select! {
                    Some(Ok(values)) = feedback_stream.next(), if feedback => {
                        let _ = out.send(protocol::action_feedback(id.as_deref(), &action, values)).await;
                    }
                    done = &mut result => break match done {
                        Ok((status, values)) => (status.to_rcl(), values.map_err(|e| e.to_string())),
                        Err(e) => (STATUS_UNKNOWN, Err(e.to_string())),
                    },
                }
            };
            if let Some(id) = &id {
                goals.lock().remove(id);
            }
            if let Err(error) = &values {
                journal.record(&caller, "goal_failed", &action, error);
            }
            let _ = out.send(reply(status, values)).await;
        });
    }

    async fn goal_client(
        &self,
        action: &str,
        action_type: &str,
    ) -> Result<Arc<r2r::ActionClientUntyped>, String> {
        let action_type = protocol::full_type(action_type, "action");
        if self.routes.action(action, &action_type).is_none() {
            return Err(format!("{action} ({action_type}) is not open"));
        }
        self.clients.action(action, &action_type).await
    }

    pub fn cancel_goal(&self, id: &str) {
        let cancel = self.goals.lock().get(id).map(|goal| goal.cancel());
        if let Some(Ok(cancel)) = cancel {
            self.journal.record(&self.caller, "cancel", id, "");
            tokio::spawn(cancel);
        }
    }
}

enum Call {
    Answered(Value),
    Request(Arc<ClientUntyped>, Value),
}

/// ROS drops a request sent before its service is discovered, and nothing ever answers it.
async fn request(
    client: &ClientUntyped,
    service: &str,
    args: Value,
    wait: Duration,
) -> Result<Value, String> {
    let deadline = Instant::now() + wait;
    let available = Node::is_available(client).map_err(|e| e.to_string())?;
    timeout(wait.min(SERVICE_DISCOVERY_TIMEOUT), available)
        .await
        .map_err(|_| format!("{service} is not reachable: no node serves it"))?
        .map_err(|e| e.to_string())?;
    let pending = client.request(args).map_err(|e| e.to_string())?;
    match timeout_at(deadline, pending).await {
        Ok(Ok(Ok(values))) => Ok(values),
        Ok(Ok(Err(e)) | Err(e)) => Err(e.to_string()),
        Err(_) => Err(format!("{service} did not answer within {wait:?}")),
    }
}
