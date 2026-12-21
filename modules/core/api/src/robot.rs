use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use tokio::sync::{broadcast, mpsc, oneshot, watch};

use crate::frame::JointFrame;
use crate::journal::Journal;
use crate::mesh::MeshRequest;

pub struct Target {
    pub client_id: String,
    pub frame: JointFrame,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Delegation {
    pub client_id: String,
    pub name: String,
}

pub struct DelegationRequest {
    pub client_id: String,
    pub name: Option<String>,
    pub reply: oneshot::Sender<String>,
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
    pub active_client: watch::Sender<String>,
    /// Open sockets per client: a page that reconnects has two until the dead one is noticed.
    pub clients: Arc<Mutex<BTreeMap<String, usize>>>,
    pub sockets: watch::Sender<i32>,
    pub requests: mpsc::UnboundedSender<Request>,
    pub meshes: mpsc::UnboundedSender<MeshRequest>,
    pub delegation: watch::Sender<Option<Delegation>>,
    pub delegations: mpsc::UnboundedSender<DelegationRequest>,
    pub journal: Journal,
}

pub struct LinkRequests {
    pub control: mpsc::UnboundedReceiver<Request>,
    pub meshes: mpsc::UnboundedReceiver<MeshRequest>,
    pub delegations: mpsc::UnboundedReceiver<DelegationRequest>,
}

impl RobotLink {
    pub fn new() -> (Self, LinkRequests) {
        let (requests, control) = mpsc::unbounded_channel();
        let (meshes, mesh_requests) = mpsc::unbounded_channel();
        let (delegations, delegation_requests) = mpsc::unbounded_channel();
        let link = Self {
            targets: watch::channel(None).0,
            states: broadcast::channel(16).0,
            joint_names: watch::channel(Vec::new()).0,
            active_client: watch::channel(String::new()).0,
            clients: Arc::default(),
            sockets: watch::channel(0).0,
            requests,
            meshes,
            delegation: watch::channel(None).0,
            delegations,
            journal: Journal::default(),
        };
        let pending = LinkRequests {
            control,
            meshes: mesh_requests,
            delegations: delegation_requests,
        };
        (link, pending)
    }

    pub fn socket_opened(&self, client_id: &str) {
        let mut clients = self.clients.lock().unwrap();
        *clients.entry(client_id.to_owned()).or_default() += 1;
    }

    /// Whether this was the client's last socket.
    pub fn socket_closed(&self, client_id: &str) -> bool {
        let mut clients = self.clients.lock().unwrap();
        if let Some(open) = clients.get_mut(client_id).filter(|open| **open > 1) {
            *open -= 1;
            return false;
        }
        clients.remove(client_id);
        true
    }

    pub fn is_active(&self, client_id: &str) -> bool {
        *self.active_client.borrow() == client_id
    }

    pub fn delegated_to(&self, name: &str) -> Option<String> {
        self.delegation
            .borrow()
            .as_ref()
            .filter(|d| d.name == name && self.is_active(&d.client_id))
            .map(|d| d.client_id.clone())
    }

    pub fn is_delegating(&self, client_id: &str) -> bool {
        self.delegation
            .borrow()
            .as_ref()
            .is_some_and(|d| d.client_id == client_id)
    }

    pub fn active_target(&self, target: Option<&Target>) -> Option<JointFrame> {
        target
            .filter(|t| self.is_active(&t.client_id))
            .map(|t| t.frame.clone())
    }
}
