use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

use axum::extract::ws::Message;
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
    messages: VecDeque<Message>,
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
    pub fn offer(&self, message: Message) -> bool {
        let mut queued = self.topics.queued.lock().unwrap();
        if queued.closed {
            return false;
        }
        queued.bytes += size(&message);
        queued.messages.push_back(message);
        while queued.bytes > QUEUED_TOPIC_BYTES && queued.messages.len() > 1 {
            let oldest = queued.messages.pop_front().unwrap();
            queued.bytes -= size(&oldest);
        }
        drop(queued);
        self.topics.ready.notify_one();
        true
    }
}

impl Outbox {
    pub async fn next(&mut self) -> Option<Message> {
        loop {
            if let Ok(reply) = self.replies.try_recv() {
                return Some(reply.into());
            }
            if let Some(message) = self.topics.pop() {
                return Some(message);
            }
            tokio::select! {
                reply = self.replies.recv() => return reply.map(Message::from),
                _ = self.topics.ready.notified() => {}
            }
        }
    }
}

impl TopicQueue {
    fn pop(&self) -> Option<Message> {
        let mut queued = self.queued.lock().unwrap();
        let message = queued.messages.pop_front()?;
        queued.bytes -= size(&message);
        Some(message)
    }
}

fn size(message: &Message) -> usize {
    match message {
        Message::Text(text) => text.len(),
        Message::Binary(bytes) => bytes.len(),
        _ => 0,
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
