use std::collections::HashMap;
use std::sync::{Arc, mpsc};
use std::time::Duration;

use parking_lot::Mutex;
use r2r::Node;
use tokio::sync::oneshot;

const SPIN_TIMEOUT: Duration = Duration::from_millis(5);

type NodeTask = Box<dyn FnOnce(&mut Node) + Send>;

pub const NODE_GONE: &str = "the ROS node of lucy_api stopped";

#[derive(Clone)]
pub struct NodeHandle {
    tasks: mpsc::Sender<NodeTask>,
    own_readers: Arc<Mutex<HashMap<String, Arc<()>>>>,
}

impl NodeHandle {
    pub fn spin(mut node: Node) -> Self {
        let (tasks, pending) = mpsc::channel::<NodeTask>();
        std::thread::spawn(move || {
            loop {
                while let Ok(task) = pending.try_recv() {
                    task(&mut node);
                }
                node.spin_once(SPIN_TIMEOUT);
            }
        });
        Self {
            tasks,
            own_readers: Arc::default(),
        }
    }

    /// Counts this node as a reader of `topic` for as long as the answer is kept.
    pub fn read_by_us(&self, topic: &str) -> Arc<()> {
        let mut readers = self.own_readers.lock();
        Arc::clone(readers.entry(topic.to_owned()).or_default())
    }

    pub fn own_readers_of(&self, topic: &str) -> usize {
        let readers = self.own_readers.lock();
        readers.get(topic).map_or(0, |r| Arc::strong_count(r) - 1)
    }

    pub async fn stop(&self) {
        let (stopped, wait) = oneshot::channel();
        let task: NodeTask = Box::new(move |_| {
            let _ = stopped.send(());
            loop {
                std::thread::park();
            }
        });
        if self.tasks.send(task).is_ok() {
            let _ = wait.await;
        }
    }

    pub async fn run<R: Send + 'static>(
        &self,
        task: impl FnOnce(&mut Node) -> R + Send + 'static,
    ) -> Option<R> {
        let (reply, answer) = oneshot::channel();
        let task: NodeTask = Box::new(move |node| {
            let _ = reply.send(task(node));
        });
        self.tasks.send(task).ok()?;
        answer.await.ok()
    }
}
