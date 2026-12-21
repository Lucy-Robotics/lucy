use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

use axum::extract::ws::Utf8Bytes;
use tokio::sync::{Notify, mpsc};

pub const QUEUED_TOPIC_BYTES: usize = 8 << 20;

pub struct Outbox {
    replies: mpsc::Receiver<String>,
    topics: Arc<TopicQueue>,
}

#[derive(Clone)]
pub struct TopicSender {
    topics: Arc<TopicQueue>,
}

#[derive(Default)]
struct TopicQueue {
    queued: Mutex<Queued>,
    ready: Notify,
}

#[derive(Default)]
struct Queued {
    messages: VecDeque<Utf8Bytes>,
    bytes: usize,
    closed: bool,
}

pub fn outbox(replies: usize) -> (mpsc::Sender<String>, TopicSender, Outbox) {
    let (reply_tx, replies) = mpsc::channel(replies);
    let topics = Arc::new(TopicQueue::default());
    let sender = TopicSender {
        topics: topics.clone(),
    };
    (reply_tx, sender, Outbox { replies, topics })
}

impl TopicSender {
    pub fn offer(&self, text: Utf8Bytes) -> bool {
        let mut queued = self.topics.queued.lock().unwrap();
        if queued.closed {
            return false;
        }
        queued.bytes += text.len();
        queued.messages.push_back(text);
        while queued.bytes > QUEUED_TOPIC_BYTES && queued.messages.len() > 1 {
            let oldest = queued.messages.pop_front().unwrap();
            queued.bytes -= oldest.len();
        }
        drop(queued);
        self.topics.ready.notify_one();
        true
    }
}

impl Outbox {
    pub async fn next(&mut self) -> Option<Utf8Bytes> {
        loop {
            if let Ok(reply) = self.replies.try_recv() {
                return Some(reply.into());
            }
            if let Some(text) = self.topics.pop() {
                return Some(text);
            }
            tokio::select! {
                reply = self.replies.recv() => return reply.map(Utf8Bytes::from),
                _ = self.topics.ready.notified() => {}
            }
        }
    }
}

impl TopicQueue {
    fn pop(&self) -> Option<Utf8Bytes> {
        let mut queued = self.queued.lock().unwrap();
        let text = queued.messages.pop_front()?;
        queued.bytes -= text.len();
        Some(text)
    }
}

impl Drop for Outbox {
    fn drop(&mut self) {
        *self.topics.queued.lock().unwrap() = Queued {
            closed: true,
            ..Queued::default()
        };
    }
}
