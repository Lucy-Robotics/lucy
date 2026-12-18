use tokio::sync::{broadcast, mpsc, oneshot, watch};

use crate::frame::JointFrame;

pub struct Target {
    pub client_id: String,
    pub frame: JointFrame,
}

pub enum Request {
    Control {
        client_id: String,
        acquire: bool,
        reply: oneshot::Sender<String>,
    },
    Goodbye(String),
}

#[derive(Clone)]
pub struct RobotLink {
    pub targets: watch::Sender<Option<Target>>,
    pub states: broadcast::Sender<JointFrame>,
    pub active_client: watch::Sender<String>,
    pub requests: mpsc::UnboundedSender<Request>,
}

impl RobotLink {
    pub fn new() -> (Self, mpsc::UnboundedReceiver<Request>) {
        let (requests, receiver) = mpsc::unbounded_channel();
        let link = Self {
            targets: watch::channel(None).0,
            states: broadcast::channel(16).0,
            active_client: watch::channel(String::new()).0,
            requests,
        };
        (link, receiver)
    }

    pub fn is_active(&self, client_id: &str) -> bool {
        *self.active_client.borrow() == client_id
    }

    pub fn active_target(&self, target: Option<&Target>) -> Option<JointFrame> {
        target
            .filter(|t| self.is_active(&t.client_id))
            .map(|t| t.frame.clone())
    }
}
