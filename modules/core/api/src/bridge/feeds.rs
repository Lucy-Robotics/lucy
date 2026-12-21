use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Weak};
use std::time::{Duration, Instant};

use axum::extract::ws::Message;
use futures_util::{Stream, StreamExt};
use r2r::qos::{DurabilityPolicy, ReliabilityPolicy};
use tokio::sync::Mutex;
use tokio::task::JoinHandle;

use super::convert;
use super::outbox::TopicSender;
use super::protocol::QosRequest;
use super::qos;
use crate::ros_node::{NODE_GONE, NodeHandle};

type Key = (String, String, bool, bool, usize, bool);

pub struct Feeds {
    node: NodeHandle,
    open: Mutex<HashMap<Key, Weak<Feed>>>,
}

pub struct Feed {
    fanout: Arc<parking_lot::Mutex<Fanout>>,
    relay: JoinHandle<()>,
}

pub struct Reading {
    feed: Arc<Feed>,
    _alive: Arc<()>,
}

struct Fanout {
    latched: VecDeque<Message>,
    keep: usize,
    readers: Vec<Reader>,
}

struct Reader {
    alive: Weak<()>,
    topics: TopicSender,
    throttle: Duration,
    last_sent: Option<Instant>,
}

impl Drop for Feed {
    fn drop(&mut self) {
        self.relay.abort();
    }
}

impl Feed {
    pub fn read(self: Arc<Self>, topics: TopicSender, throttle: Duration) -> Reading {
        let alive = Arc::new(());
        let mut fanout = self.fanout.lock();
        if fanout.replay(&topics) {
            fanout.readers.push(Reader {
                alive: Arc::downgrade(&alive),
                topics,
                throttle,
                last_sent: None,
            });
        }
        drop(fanout);
        Reading {
            feed: self,
            _alive: alive,
        }
    }
}

impl Reading {
    pub fn replay(&self, topics: &TopicSender) {
        self.feed.fanout.lock().replay(topics);
    }
}

impl Fanout {
    fn replay(&self, topics: &TopicSender) -> bool {
        self.latched
            .iter()
            .all(|message| topics.offer(message.clone()))
    }

    fn send(&mut self, message: Message) {
        if self.keep > 0 {
            if self.latched.len() == self.keep {
                self.latched.pop_front();
            }
            self.latched.push_back(message.clone());
        }
        self.readers.retain_mut(|reader| {
            if reader.alive.strong_count() == 0 {
                return false;
            }
            if reader
                .last_sent
                .is_some_and(|at| at.elapsed() < reader.throttle)
            {
                return true;
            }
            reader.last_sent = Some(Instant::now());
            reader.topics.offer(message.clone())
        });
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
        cbor: bool,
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
        let keep = if transient { qos.depth } else { 0 };
        let best_effort = qos.reliability == ReliabilityPolicy::BestEffort;
        let key = (
            topic.to_owned(),
            msg_type.to_owned(),
            transient,
            best_effort,
            qos.depth,
            cbor,
        );
        if let Some(feed) = open.get(&key).and_then(Weak::upgrade) {
            return Ok(feed);
        }
        let (name, ty) = (topic.to_owned(), msg_type.to_owned());
        let stream = self
            .node
            .run(move |node| node.subscribe_raw(&name, &ty, qos))
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot subscribe to {topic}: {e}"))?;
        let fanout = Arc::new(parking_lot::Mutex::new(Fanout {
            latched: VecDeque::new(),
            keep,
            readers: Vec::new(),
        }));
        let relay = tokio::spawn(relay(
            topic.to_owned(),
            msg_type.to_owned(),
            stream,
            cbor,
            Arc::clone(&fanout),
        ));
        let feed = Arc::new(Feed { fanout, relay });
        open.insert(key, Arc::downgrade(&feed));
        Ok(feed)
    }
}

async fn relay(
    topic: String,
    msg_type: String,
    mut stream: impl Stream<Item = Vec<u8>> + Unpin,
    cbor: bool,
    fanout: Arc<parking_lot::Mutex<Fanout>>,
) {
    while let Some(raw) = stream.next().await {
        if let Some(message) = convert::publish_message(&topic, &msg_type, raw, cbor).await {
            fanout.lock().send(message);
        }
    }
}
