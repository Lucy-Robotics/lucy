use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use parking_lot::Mutex;
use tokio::sync::{broadcast, mpsc, oneshot, watch};

use crate::frame::JointFrame;
use crate::mesh::MeshRequest;

pub struct Target {
    pub client_id: String,
    pub frame: JointFrame,
}

pub struct ControlReply {
    pub active_client: String,
    pub refused: String,
}

pub enum Request {
    Control {
        client_id: String,
        acquire: bool,
        reply: oneshot::Sender<ControlReply>,
    },
    Goodbye(String),
}

#[derive(Clone)]
pub struct RobotLink {
    pub targets: watch::Sender<Option<Target>>,
    pub states: broadcast::Sender<JointFrame>,
    pub joint_names: watch::Sender<Vec<String>>,
    pub description: watch::Sender<String>,
    pub active_client: watch::Sender<String>,
    pub is_handing_over: Arc<AtomicBool>,
    pub clients: Arc<Mutex<BTreeMap<String, usize>>>,
    pub sockets: watch::Sender<i32>,
    pub requests: mpsc::UnboundedSender<Request>,
    pub meshes: mpsc::UnboundedSender<MeshRequest>,
}

pub struct LinkRequests {
    pub control: mpsc::UnboundedReceiver<Request>,
    pub meshes: mpsc::UnboundedReceiver<MeshRequest>,
}

impl RobotLink {
    pub fn new() -> (Self, LinkRequests) {
        let (requests, control) = mpsc::unbounded_channel();
        let (meshes, mesh_requests) = mpsc::unbounded_channel();
        let link = Self {
            targets: watch::channel(None).0,
            states: broadcast::channel(16).0,
            joint_names: watch::channel(Vec::new()).0,
            description: watch::channel(String::new()).0,
            active_client: watch::channel(String::new()).0,
            is_handing_over: Arc::default(),
            clients: Arc::default(),
            sockets: watch::channel(0).0,
            requests,
            meshes,
        };
        let pending = LinkRequests {
            control,
            meshes: mesh_requests,
        };
        (link, pending)
    }

    pub fn socket_opened(&self, client_id: &str) {
        *self.clients.lock().entry(client_id.to_owned()).or_default() += 1;
    }

    pub fn socket_closed(&self, client_id: &str) -> bool {
        let mut clients = self.clients.lock();
        if let Some(open) = clients.get_mut(client_id).filter(|open| **open > 1) {
            *open -= 1;
            return false;
        }
        clients.remove(client_id);
        true
    }

    pub fn is_active(&self, client_id: &str) -> bool {
        !self.is_handing_over.load(Ordering::SeqCst) && *self.active_client.borrow() == client_id
    }

    pub fn is_held_by_another(&self, client_id: &str) -> bool {
        let active = self.active_client.borrow();
        !active.is_empty() && *active != client_id
    }

    pub fn active_target(&self, target: Option<&Target>) -> Option<JointFrame> {
        target
            .filter(|t| self.is_active(&t.client_id))
            .map(|t| t.frame.clone())
    }
}
