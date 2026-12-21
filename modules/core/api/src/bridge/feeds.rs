use std::collections::HashMap;
use std::sync::{Arc, Weak};

use futures_util::{Stream, StreamExt};
use r2r::qos::{DurabilityPolicy, ReliabilityPolicy};
use serde_json::Value;
use tokio::sync::{Mutex, broadcast, watch};
use tokio::task::JoinHandle;

use super::protocol::{self, QosRequest};
use super::{bytes, qos};
use crate::ros_node::{NODE_GONE, NodeHandle};

const BACKLOG: usize = 32;

type Key = (String, String, bool, bool, usize);

pub struct Feeds {
    node: NodeHandle,
    open: Mutex<HashMap<Key, Weak<Feed>>>,
}

pub struct Feed {
    messages: broadcast::Sender<Arc<str>>,
    latched: Option<watch::Receiver<Option<Arc<str>>>>,
    relay: JoinHandle<()>,
}

impl Drop for Feed {
    fn drop(&mut self) {
        self.relay.abort();
    }
}

impl Feed {
    pub fn receive(&self) -> (Option<Arc<str>>, broadcast::Receiver<Arc<str>>) {
        let messages = self.messages.subscribe();
        let last = self.latched.as_ref().and_then(|last| last.borrow().clone());
        (last, messages)
    }
}

impl Feeds {
    pub fn new(node: NodeHandle) -> Self {
        Self {
            node,
            open: Mutex::default(),
        }
    }

    pub async fn feed(
        &self,
        topic: &str,
        msg_type: &str,
        requested: Option<QosRequest>,
    ) -> Result<Arc<Feed>, String> {
        let mut open = self.open.lock().await;
        open.retain(|_, feed| feed.strong_count() > 0);
        let name = topic.to_owned();
        let qos = self
            .node
            .run(move |node| match requested {
                Some(requested) => qos::requested(&requested),
                None => qos::matching_publishers(node, &name),
            })
            .await
            .ok_or(NODE_GONE)?;
        let transient = qos.durability == DurabilityPolicy::TransientLocal;
        let best_effort = qos.reliability == ReliabilityPolicy::BestEffort;
        let key = (
            topic.to_owned(),
            msg_type.to_owned(),
            transient,
            best_effort,
            qos.depth,
        );
        if let Some(feed) = open.get(&key).and_then(Weak::upgrade) {
            return Ok(feed);
        }
        let (name, ty) = (topic.to_owned(), msg_type.to_owned());
        let stream = self
            .node
            .run(move |node| node.subscribe_untyped(&name, &ty, qos))
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot subscribe to {topic}: {e}"))?;
        let (messages, _) = broadcast::channel(BACKLOG);
        let (last, latched) = match transient {
            true => {
                let (last, latched) = watch::channel(None);
                (Some(last), Some(latched))
            }
            false => (None, None),
        };
        let relay = tokio::spawn(relay(
            topic.to_owned(),
            msg_type.to_owned(),
            stream,
            messages.clone(),
            last,
        ));
        let feed = Arc::new(Feed {
            messages,
            latched,
            relay,
        });
        open.insert(key, Arc::downgrade(&feed));
        Ok(feed)
    }
}

async fn relay(
    topic: String,
    msg_type: String,
    mut stream: impl Stream<Item = r2r::Result<Value>> + Unpin,
    messages: broadcast::Sender<Arc<str>>,
    last: Option<watch::Sender<Option<Arc<str>>>>,
) {
    while let Some(message) = stream.next().await {
        let Ok(mut msg) = message else { continue };
        bytes::bytes_to_base64(&msg_type, &mut msg);
        let text: Arc<str> = protocol::publish(&topic, msg).into();
        if let Some(last) = &last {
            last.send_replace(Some(text.clone()));
        }
        let _ = messages.send(text);
    }
}
