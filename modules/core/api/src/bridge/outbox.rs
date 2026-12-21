use std::sync::Arc;

use tokio::sync::{OwnedSemaphorePermit, Semaphore, mpsc};

pub const QUEUED_TOPIC_BYTES: usize = 8 << 20;

pub struct Outbox {
    replies: mpsc::Receiver<String>,
    topics: mpsc::UnboundedReceiver<(Arc<str>, OwnedSemaphorePermit)>,
}

#[derive(Clone)]
pub struct TopicSender {
    queue: mpsc::UnboundedSender<(Arc<str>, OwnedSemaphorePermit)>,
    budget: Arc<Semaphore>,
}

pub struct Outgoing {
    pub text: String,
    _held: Option<OwnedSemaphorePermit>,
}

pub fn outbox(replies: usize) -> (mpsc::Sender<String>, TopicSender, Outbox) {
    let (reply_tx, replies) = mpsc::channel(replies);
    let (queue, topics) = mpsc::unbounded_channel();
    let budget = Arc::new(Semaphore::new(QUEUED_TOPIC_BYTES));
    (
        reply_tx,
        TopicSender { queue, budget },
        Outbox { replies, topics },
    )
}

impl TopicSender {
    pub fn offer(&self, text: Arc<str>) -> bool {
        let cost = text.len().clamp(1, QUEUED_TOPIC_BYTES) as u32;
        match self.budget.clone().try_acquire_many_owned(cost) {
            Ok(held) => self.queue.send((text, held)).is_ok(),
            Err(_) => !self.queue.is_closed(),
        }
    }
}

impl Outbox {
    pub async fn next(&mut self) -> Option<Outgoing> {
        tokio::select! {
            biased;
            Some(text) = self.replies.recv() => Some(Outgoing { text, _held: None }),
            Some((text, held)) = self.topics.recv() => Some(Outgoing { text: text.to_string(), _held: Some(held) }),
            else => None,
        }
    }
}
