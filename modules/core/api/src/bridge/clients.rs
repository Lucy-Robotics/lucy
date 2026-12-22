use std::collections::HashMap;
use std::sync::Arc;

use r2r::{ActionClientUntyped, ClientUntyped, QosProfile};
use tokio::sync::Mutex;

use crate::ros_node::{NODE_GONE, NodeHandle};

type Key = (String, String);

pub struct Clients {
    node: NodeHandle,
    services: Mutex<HashMap<Key, Arc<ClientUntyped>>>,
    actions: Mutex<HashMap<Key, Arc<ActionClientUntyped>>>,
}

impl Clients {
    pub fn new(node: NodeHandle) -> Self {
        Self {
            node,
            services: Mutex::default(),
            actions: Mutex::default(),
        }
    }

    pub async fn service(&self, name: &str, srv_type: &str) -> Result<Arc<ClientUntyped>, String> {
        let mut services = self.services.lock().await;
        let key = (name.to_owned(), srv_type.to_owned());
        if let Some(client) = services.get(&key) {
            return Ok(client.clone());
        }
        let (service, ty) = key.clone();
        let client = self
            .node
            .run(move |node| {
                node.create_client_untyped(&service, &ty, QosProfile::services_default())
            })
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot reach {name}: {e}"))?;
        Ok(services.entry(key).or_insert(Arc::new(client)).clone())
    }

    pub async fn action(
        &self,
        name: &str,
        action_type: &str,
    ) -> Result<Arc<ActionClientUntyped>, String> {
        let mut actions = self.actions.lock().await;
        let key = (name.to_owned(), action_type.to_owned());
        if let Some(client) = actions.get(&key) {
            return Ok(client.clone());
        }
        let (action, ty) = key.clone();
        let client = self
            .node
            .run(move |node| node.create_action_client_untyped(&action, &ty))
            .await
            .ok_or(NODE_GONE)?
            .map_err(|e| format!("cannot reach {name}: {e}"))?;
        Ok(actions.entry(key).or_insert(Arc::new(client)).clone())
    }
}
