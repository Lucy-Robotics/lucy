use tokio::sync::{broadcast, watch};

use crate::frame::JointFrame;

#[derive(Clone)]
pub struct RobotLink {
    pub targets: watch::Sender<Option<JointFrame>>,
    pub states: broadcast::Sender<JointFrame>,
}

impl RobotLink {
    pub fn new() -> Self {
        Self {
            targets: watch::channel(None).0,
            states: broadcast::channel(16).0,
        }
    }
}

impl Default for RobotLink {
    fn default() -> Self {
        Self::new()
    }
}

pub async fn run_loopback(link: RobotLink) {
    let mut targets = link.targets.subscribe();
    while targets.changed().await.is_ok() {
        let target = targets.borrow_and_update().clone();
        if let Some(target) = target {
            let _ = link.states.send(target);
        }
    }
}
