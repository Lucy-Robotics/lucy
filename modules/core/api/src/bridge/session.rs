use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use std::time::{Duration, Instant};

use axum::Router;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Query, State};
use axum::http::HeaderMap;
use axum::response::Response;
use axum::routing::get;
use futures_util::{SinkExt, Stream, StreamExt};
use r2r::PublisherUntyped;
use serde::Deserialize;
use serde_json::Value;
use tokio::sync::mpsc;
use tokio::task::JoinHandle;

use super::calls::Calls;
use super::clients::Clients;
use super::protocol::{self, ClientOp, QosRequest};
use super::{bytes, qos};
use crate::journal::Caller;
use crate::robot::RobotLink;
use crate::ros_node::{NODE_GONE, NodeHandle};
use crate::routes::{Access, RouteTable};

const OUTGOING_QUEUE: usize = 256;

#[derive(Clone)]
pub struct BridgeState {
    pub node: NodeHandle,
    pub routes: Arc<RouteTable>,
    pub link: RobotLink,
    clients: Arc<Clients>,
}

impl BridgeState {
    pub fn new(node: NodeHandle, routes: Arc<RouteTable>, link: RobotLink) -> Self {
        let clients = Arc::new(Clients::new(node.clone()));
        Self {
            node,
            routes,
            link,
            clients,
        }
    }
}

pub fn router(state: BridgeState) -> Router {
    Router::new().route("/ros", get(upgrade)).with_state(state)
}

#[derive(Deserialize)]
struct SessionQuery {
    #[serde(default)]
    client_id: String,
}

async fn upgrade(
    ws: WebSocketUpgrade,
    State(state): State<BridgeState>,
    Query(query): Query<SessionQuery>,
    headers: HeaderMap,
) -> Response {
    let caller = Caller::new(&query.client_id, &headers);
    ws.on_upgrade(move |socket| run(socket, state, caller))
}

struct Subscription {
    ids: HashSet<String>,
    forward: JoinHandle<()>,
}

struct Advertised {
    msg_type: String,
    control: bool,
    last_allowed: Option<bool>,
    publisher: PublisherUntyped,
}

struct Session {
    state: BridgeState,
    caller: Caller,
    out: mpsc::Sender<String>,
    subscriptions: HashMap<String, Subscription>,
    publishers: HashMap<String, Advertised>,
    calls: Calls,
}

async fn run(socket: WebSocket, state: BridgeState, caller: Caller) {
    let (mut sink, mut incoming) = socket.split();
    let (out, mut outgoing) = mpsc::channel::<String>(OUTGOING_QUEUE);
    let writer = tokio::spawn(async move {
        while let Some(text) = outgoing.recv().await {
            if sink.send(Message::Text(text.into())).await.is_err() {
                return;
            }
        }
    });
    let sockets = state.link.sockets.clone();
    sockets.send_modify(|open| *open += 1);
    let calls = Calls::new(
        state.node.clone(),
        state.routes.clone(),
        state.clients.clone(),
        out.clone(),
        state.link.journal.clone(),
        caller.clone(),
    );
    let mut session = Session {
        state,
        caller,
        out,
        calls,
        subscriptions: HashMap::new(),
        publishers: HashMap::new(),
    };
    while let Some(Ok(message)) = incoming.next().await {
        match message {
            Message::Text(text) => session.handle(&text).await,
            Message::Close(_) => break,
            _ => {}
        }
    }
    session.close().await;
    sockets.send_modify(|open| *open -= 1);
    writer.abort();
}

impl Session {
    async fn handle(&mut self, text: &str) {
        let applied = match protocol::parse(text) {
            Ok(op) => self.apply(op).await,
            Err(message) => Err(message),
        };
        if let Err(message) = applied {
            let _ = self.out.send(protocol::error(&message)).await;
        }
    }

    async fn apply(&mut self, op: ClientOp) -> Result<(), String> {
        match op {
            ClientOp::Subscribe {
                id,
                topic,
                msg_type,
                throttle_rate,
                qos,
            } => {
                let id = id.unwrap_or_else(|| topic.clone());
                let throttle = Duration::from_millis(throttle_rate);
                self.subscribe(id, topic, msg_type, throttle, qos).await
            }
            ClientOp::Unsubscribe { id, topic } => {
                self.unsubscribe(id, &topic);
                Ok(())
            }
            ClientOp::Advertise {
                topic,
                msg_type,
                latch,
            } => self.advertise(topic, msg_type, latch).await,
            ClientOp::Unadvertise { topic } => {
                if let Some(advertised) = self.publishers.remove(&topic) {
                    destroy(&self.state.node, advertised).await;
                }
                Ok(())
            }
            ClientOp::Publish { topic, msg } => self.publish(&topic, msg),
            ClientOp::CallService {
                id,
                service,
                srv_type,
                args,
                timeout,
            } => {
                self.calls
                    .call_service(id, service, srv_type, args, timeout)
                    .await;
                Ok(())
            }
            ClientOp::SendActionGoal {
                id,
                action,
                action_type,
                args,
                feedback,
            } => {
                self.calls
                    .send_goal(id, action, action_type, args, feedback)
                    .await;
                Ok(())
            }
            ClientOp::CancelActionGoal { id, .. } => {
                self.calls.cancel_goal(&id);
                Ok(())
            }
        }
    }

    async fn subscribe(
        &mut self,
        id: String,
        topic: String,
        msg_type: String,
        throttle: Duration,
        requested: Option<QosRequest>,
    ) -> Result<(), String> {
        if let Some(existing) = self.subscriptions.get_mut(&topic) {
            existing.ids.insert(id);
            return Ok(());
        }
        let msg_type = match msg_type.is_empty() {
            true => topic_type(&self.state.node, &topic).await?,
            false => protocol::full_type(&msg_type, "msg"),
        };
        if self
            .state
            .routes
            .topic(&topic, &msg_type, Access::Subscribe)
            .is_none()
        {
            return Err(format!("{topic} ({msg_type}) is not open for subscribing"));
        }
        let (name, ty) = (topic.clone(), msg_type.clone());
        let stream = self
            .state
            .node
            .run(move |node| {
                let qos = match requested {
                    Some(requested) => qos::requested(&requested),
                    None => qos::matching_publishers(node, &name),
                };
                node.subscribe_untyped(&name, &ty, qos)
            })
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot subscribe to {topic}: {e}"))?;
        let forward = tokio::spawn(forward(
            topic.clone(),
            msg_type,
            stream,
            self.out.clone(),
            throttle,
        ));
        let ids = HashSet::from([id]);
        self.subscriptions
            .insert(topic, Subscription { ids, forward });
        Ok(())
    }

    fn unsubscribe(&mut self, id: Option<String>, topic: &str) {
        let Some(subscription) = self.subscriptions.get_mut(topic) else {
            return;
        };
        match id {
            Some(id) => {
                subscription.ids.remove(&id);
            }
            None => subscription.ids.clear(),
        }
        if subscription.ids.is_empty()
            && let Some(subscription) = self.subscriptions.remove(topic)
        {
            subscription.forward.abort();
        }
    }

    async fn advertise(
        &mut self,
        topic: String,
        msg_type: String,
        latch: bool,
    ) -> Result<(), String> {
        let msg_type = protocol::full_type(&msg_type, "msg");
        let Some(route) = self.state.routes.topic(&topic, &msg_type, Access::Publish) else {
            return Err(format!("{topic} ({msg_type}) is not open for publishing"));
        };
        let control = route.control;
        if self
            .publishers
            .get(&topic)
            .is_some_and(|p| p.msg_type == msg_type)
        {
            return Ok(());
        }
        let (name, ty) = (topic.clone(), msg_type.clone());
        let publisher = self
            .state
            .node
            .run(move |node| node.create_publisher_untyped(&name, &ty, qos::advertised(latch)))
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot advertise {topic}: {e}"))?;
        let advertised = Advertised {
            msg_type,
            control,
            last_allowed: None,
            publisher,
        };
        if let Some(previous) = self.publishers.insert(topic, advertised) {
            destroy(&self.state.node, previous).await;
        }
        Ok(())
    }

    fn publish(&mut self, topic: &str, mut msg: Value) -> Result<(), String> {
        let allowed = self.holds_control();
        let Some(advertised) = self.publishers.get_mut(topic) else {
            return Err(format!("advertise {topic} before publishing on it"));
        };
        if advertised.control {
            let refused = match allowed {
                true => String::new(),
                false => format!("{topic} moves the robot: take control first"),
            };
            if advertised.last_allowed.replace(allowed) != Some(allowed) {
                let journal = &self.state.link.journal;
                journal.record(&self.caller, "publish", topic, &refused);
            }
            if !allowed {
                return Err(refused);
            }
        }
        bytes::base64_to_bytes(&advertised.msg_type, &mut msg);
        advertised
            .publisher
            .publish(msg)
            .map_err(|e| format!("cannot publish on {topic}: {e}"))
    }

    fn holds_control(&self) -> bool {
        !self.caller.client.is_empty() && self.state.link.is_active(&self.caller.client)
    }

    async fn close(mut self) {
        for (_, subscription) in self.subscriptions.drain() {
            subscription.forward.abort();
        }
        for (_, advertised) in std::mem::take(&mut self.publishers) {
            destroy(&self.state.node, advertised).await;
        }
    }
}

async fn topic_type(node: &NodeHandle, topic: &str) -> Result<String, String> {
    let types = node
        .run(|node| node.get_topic_names_and_types())
        .await
        .ok_or(NODE_GONE)?
        .map_err(|e| e.to_string())?;
    types
        .get(topic)
        .and_then(|types| types.first().cloned())
        .ok_or_else(|| format!("{topic} has no type yet: name it in the subscribe message"))
}

async fn destroy(node: &NodeHandle, advertised: Advertised) {
    let publisher = advertised.publisher;
    node.run(move |node| node.destroy_publisher_untyped(publisher))
        .await;
}

async fn forward(
    topic: String,
    msg_type: String,
    mut stream: impl Stream<Item = r2r::Result<Value>> + Unpin,
    out: mpsc::Sender<String>,
    throttle: Duration,
) {
    let mut last_sent: Option<Instant> = None;
    while let Some(message) = stream.next().await {
        let Ok(mut msg) = message else { continue };
        if last_sent.is_some_and(|at| at.elapsed() < throttle) {
            continue;
        }
        last_sent = Some(Instant::now());
        bytes::bytes_to_base64(&msg_type, &mut msg);
        if out.send(protocol::publish(&topic, msg)).await.is_err() {
            return;
        }
    }
}
