use std::path::Path;
use std::sync::Arc;

use axum::extract::State;
use axum::routing::get;
use axum::{Json, Router};
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};

const CATALOG: &str = "installer/modules.json";
const INSTALLED: &str = ".lucy/installed.json";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Access {
    Subscribe,
    Publish,
    Both,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TopicRoute {
    pub name: String,
    #[serde(rename = "type")]
    pub msg_type: String,
    pub access: Access,
    #[serde(default)]
    pub control: bool,
    #[serde(default)]
    pub module: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NamedRoute {
    pub name: String,
    #[serde(rename = "type")]
    pub interface: String,
    #[serde(default)]
    pub module: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StreamRoute {
    pub kind: String,
    pub name: String,
    #[serde(rename = "type")]
    pub msg_type: String,
    #[serde(default)]
    pub module: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DelegateRoute {
    pub name: String,
    pub targets: String,
    pub follow: String,
    #[serde(default)]
    pub module: String,
}

#[derive(Debug, Default, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RouteTable {
    #[serde(default)]
    pub topic: Vec<TopicRoute>,
    #[serde(default)]
    pub service: Vec<NamedRoute>,
    #[serde(default)]
    pub action: Vec<NamedRoute>,
    #[serde(default)]
    pub stream: Vec<StreamRoute>,
    #[serde(default)]
    pub delegate: Vec<DelegateRoute>,
}

#[derive(Deserialize)]
struct Catalog {
    modules: Vec<CatalogModule>,
}

#[derive(Deserialize)]
struct CatalogModule {
    id: String,
    #[serde(default)]
    default: bool,
    #[serde(default)]
    api: RouteTable,
}

#[derive(Deserialize)]
struct Installed {
    modules: Vec<String>,
    #[serde(default)]
    user: Vec<CatalogModule>,
}

impl RouteTable {
    pub fn load(root: &Path) -> Result<Self, String> {
        let mut catalog: Catalog = read_json(&root.join(CATALOG))?;
        let installed = root.join(INSTALLED);
        let installed = match installed.exists() {
            true => {
                let installed: Installed = read_json(&installed)?;
                catalog.modules.extend(installed.user);
                Some(installed.modules)
            }
            false => None,
        };
        let mut table = Self::default();
        for module in catalog.modules {
            let wanted = match &installed {
                Some(ids) => ids.contains(&module.id),
                None => module.default || module.id == "core",
            };
            if wanted {
                table.extend(&module.id, module.api);
            }
        }
        Ok(table)
    }

    fn extend(&mut self, module: &str, api: RouteTable) {
        self.topic
            .extend(owned_by(module, api.topic, |r| &mut r.module));
        self.service
            .extend(owned_by(module, api.service, |r| &mut r.module));
        self.action
            .extend(owned_by(module, api.action, |r| &mut r.module));
        self.stream
            .extend(owned_by(module, api.stream, |r| &mut r.module));
        self.delegate
            .extend(owned_by(module, api.delegate, |r| &mut r.module));
    }

    pub fn topic(&self, name: &str, msg_type: &str, wanted: Access) -> Option<&TopicRoute> {
        self.topic.iter().find(|r| {
            (r.access == Access::Both || r.access == wanted)
                && matches(&r.name, name)
                && matches(&r.msg_type, msg_type)
        })
    }

    pub fn service(&self, name: &str, interface: &str) -> Option<&NamedRoute> {
        find_named(&self.service, name, interface)
    }

    pub fn declares_service(&self, name: &str) -> bool {
        self.service.iter().any(|r| matches(&r.name, name))
    }

    pub fn action(&self, name: &str, interface: &str) -> Option<&NamedRoute> {
        find_named(&self.action, name, interface)
    }

    pub fn stream(&self, kind: &str, name: &str, msg_type: &str) -> Option<&StreamRoute> {
        self.stream
            .iter()
            .find(|r| r.kind == kind && matches(&r.name, name) && matches(&r.msg_type, msg_type))
    }

    pub fn delegate(&self, name: &str) -> Option<&DelegateRoute> {
        self.delegate.iter().find(|r| r.name == name)
    }
}

fn owned_by<T>(module: &str, routes: Vec<T>, field: fn(&mut T) -> &mut String) -> Vec<T> {
    routes
        .into_iter()
        .map(|mut route| {
            *field(&mut route) = module.to_owned();
            route
        })
        .collect()
}

fn find_named<'a>(routes: &'a [NamedRoute], name: &str, interface: &str) -> Option<&'a NamedRoute> {
    routes
        .iter()
        .find(|r| matches(&r.name, name) && matches(&r.interface, interface))
}

pub fn matches(pattern: &str, value: &str) -> bool {
    let mut parts = pattern.split('*');
    let Some(mut rest) = value.strip_prefix(parts.next().unwrap_or_default()) else {
        return false;
    };
    let parts: Vec<&str> = parts.collect();
    let Some((last, middle)) = parts.split_last() else {
        return rest.is_empty();
    };
    for part in middle {
        let Some(at) = rest.find(part) else {
            return false;
        };
        rest = &rest[at + part.len()..];
    }
    rest.ends_with(last)
}

fn read_json<T: DeserializeOwned>(path: &Path) -> Result<T, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))
}

pub fn router(table: Arc<RouteTable>) -> Router {
    Router::new()
        .route("/routes", get(list_routes))
        .with_state(table)
}

async fn list_routes(State(table): State<Arc<RouteTable>>) -> Json<RouteTable> {
    Json(table.as_ref().clone())
}
