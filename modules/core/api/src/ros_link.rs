use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use futures_util::{Stream, StreamExt};
use r2r::builtin_interfaces::msg::Duration as RosDuration;
use r2r::controller_manager_msgs::srv::ListControllers;
use r2r::lucy_msgs::srv::{ClientControl, GetMesh};
use r2r::sensor_msgs::msg::JointState;
use r2r::std_msgs::msg::{Int32, String as RosString};
use r2r::trajectory_msgs::msg::{JointTrajectory, JointTrajectoryPoint};
use r2r::{Client, Node, Publisher, QosProfile};
use tokio::sync::{mpsc, watch};
use tokio::time::{sleep, timeout};

use crate::controllers::{ControllerRoute, LoadedController, positions_for, routes_from};
use crate::frame::JointFrame;
use crate::journal::Caller;
use crate::mesh::{self, Mesh, MeshError, MeshRequest};
use crate::robot::{ControlReply, DelegationRequest, Request, RobotLink};
use crate::ros_node::NodeHandle;

const SERVICE_TIMEOUT: Duration = Duration::from_secs(2);
const HEARTBEAT_PERIOD: Duration = Duration::from_secs(1);
const ROUTE_REFRESH: Duration = Duration::from_secs(2);
const CONTROL_UNANSWERED: &str = "the client registry did not answer";
const HOLD_STEP_MS: u16 = 100;
const HOLD_PERIOD: Duration = Duration::from_millis(50);
const HOLD_ROUNDS: usize = 6;
const HOLD_SETTLE: Duration = Duration::from_millis(150);
const HOLD_TIMEOUT: Duration = Duration::from_secs(2);
const HOLD_UNCONFIRMED: &str =
    "the robot's current position could not be sent to its controllers, try again";
const MESH_TIMEOUT: Duration = Duration::from_secs(30);
const MESH_UNANSWERED: &str = "/mesh/get did not answer";

type TrajectoryPublisher = Publisher<JointTrajectory>;

pub struct RosLink {
    pub link: RobotLink,
    pub node: NodeHandle,
    pub delegations: mpsc::UnboundedReceiver<DelegationRequest>,
}

pub fn start() -> r2r::Result<RosLink> {
    let (link, requests) = RobotLink::new();
    let mut node = Node::create(r2r::Context::create()?, "lucy_api", "")?;
    let latched = QosProfile::default()
        .keep_last(1)
        .reliable()
        .transient_local();
    let joint_states = node.subscribe::<JointState>("/joint_states", QosProfile::sensor_data())?;
    let active_client = node.subscribe::<RosString>("/lucy/active_client", latched.clone())?;
    let heartbeat =
        node.create_publisher::<RosString>("/lucy/client_heartbeat", QosProfile::default())?;
    let goodbye =
        node.create_publisher::<RosString>("/lucy/client_goodbye", QosProfile::default())?;
    let control = node
        .create_client::<ClientControl::Service>("/lucy/control", QosProfile::services_default())?;
    let list = node.create_client::<ListControllers::Service>(
        "/controller_manager/list_controllers",
        QosProfile::services_default(),
    )?;
    let socket_count = node.create_publisher::<Int32>("/lucy/socket_count", latched)?;
    let meshes =
        node.create_client::<GetMesh::Service>("/mesh/get", QosProfile::services_default())?;
    let node = NodeHandle::spin(node);
    let (routes_tx, routes) = watch::channel(Vec::new());
    tokio::spawn(forward_joint_states(link.clone(), joint_states));
    tokio::spawn(track_active_client(link.clone(), active_client));
    tokio::spawn(record_control_changes(link.clone()));
    tokio::spawn(send_heartbeats(link.clone(), heartbeat));
    tokio::spawn(handle_requests(
        link.clone(),
        requests.control,
        control,
        goodbye,
        Trajectories::new(link.clone(), routes.clone(), node.clone()),
    ));
    tokio::spawn(publish_socket_count(link.sockets.subscribe(), socket_count));
    tokio::spawn(serve_meshes(Arc::new(meshes), requests.meshes));
    tokio::spawn(refresh_routes(list, routes_tx));
    tokio::spawn(forward_targets(Trajectories::new(
        link.clone(),
        routes,
        node.clone(),
    )));
    Ok(RosLink {
        link,
        node,
        delegations: requests.delegations,
    })
}

async fn publish_socket_count(mut sockets: watch::Receiver<i32>, publisher: Publisher<Int32>) {
    loop {
        let data = *sockets.borrow_and_update();
        let _ = publisher.publish(&Int32 { data });
        if sockets.changed().await.is_err() {
            return;
        }
    }
}

async fn forward_joint_states(link: RobotLink, mut states: impl Stream<Item = JointState> + Unpin) {
    let mut seq = 0u32;
    while let Some(state) = states.next().await {
        link.joint_names.send_if_modified(|names| {
            let changed = *names != state.name;
            if changed {
                names.clone_from(&state.name);
            }
            changed
        });
        seq = seq.wrapping_add(1);
        let stamp = &state.header.stamp;
        let t_us =
            u64::try_from(stamp.sec).unwrap_or(0) * 1_000_000 + u64::from(stamp.nanosec) / 1_000;
        let joints = state.position.iter().map(|&p| p as f32).collect();
        let _ = link.states.send(JointFrame {
            seq,
            t_us,
            duration_ms: 0,
            joints,
        });
    }
}

async fn track_active_client(link: RobotLink, mut active: impl Stream<Item = RosString> + Unpin) {
    while let Some(message) = active.next().await {
        link.active_client.send_replace(message.data);
    }
}

async fn record_control_changes(link: RobotLink) {
    let mut active = link.active_client.subscribe();
    let mut holder = active.borrow_and_update().clone();
    while active.changed().await.is_ok() {
        let client = active.borrow_and_update().clone();
        if client != holder {
            let caller = Caller {
                client: client.clone(),
                ..Default::default()
            };
            link.journal.record(&caller, "in_control", "", "");
            holder = client;
        }
    }
}

async fn send_heartbeats(link: RobotLink, heartbeat: Publisher<RosString>) {
    let mut tick = tokio::time::interval(HEARTBEAT_PERIOD);
    loop {
        tick.tick().await;
        let clients = link.clients.lock().unwrap().clone();
        for data in clients {
            let _ = heartbeat.publish(&RosString { data });
        }
    }
}

async fn handle_requests(
    link: RobotLink,
    mut requests: mpsc::UnboundedReceiver<Request>,
    control: Client<ClientControl::Service>,
    goodbye: Publisher<RosString>,
    mut trajectories: Trajectories,
) {
    while let Some(request) = requests.recv().await {
        match request {
            Request::Control {
                client_id,
                acquire,
                reply,
            } => {
                if acquire && !trajectories.hold_before_control().await {
                    let active_client = link.active_client.borrow().clone();
                    let _ = reply.send(ControlReply {
                        active_client,
                        refused: HOLD_UNCONFIRMED.into(),
                    });
                    continue;
                }
                let refused = match call_control(&control, client_id, acquire).await {
                    Some(response) => {
                        link.active_client.send_replace(response.active_client);
                        if response.success {
                            String::new()
                        } else {
                            response.message
                        }
                    }
                    None => CONTROL_UNANSWERED.into(),
                };
                let active_client = link.active_client.borrow().clone();
                let _ = reply.send(ControlReply {
                    active_client,
                    refused,
                });
            }
            Request::Goodbye(data) => {
                let _ = goodbye.publish(&RosString { data });
            }
        }
    }
}

async fn serve_meshes(
    client: Arc<Client<GetMesh::Service>>,
    mut requests: mpsc::UnboundedReceiver<MeshRequest>,
) {
    while let Some(request) = requests.recv().await {
        let client = client.clone();
        tokio::spawn(async move {
            let mesh = fetch_mesh(&client, request.path, request.quality).await;
            let _ = request.reply.send(mesh);
        });
    }
}

async fn fetch_mesh(
    client: &Client<GetMesh::Service>,
    path: String,
    quality: String,
) -> Result<Mesh, MeshError> {
    let failed = |e: r2r::Error| MeshError::Failed(e.to_string());
    let pending = client
        .request(&GetMesh::Request { path, quality })
        .map_err(failed)?;
    let response = timeout(MESH_TIMEOUT, pending)
        .await
        .map_err(|_| MeshError::Failed(MESH_UNANSWERED.to_owned()))?
        .map_err(failed)?;
    if !response.success {
        return Err(MeshError::NotFound(response.message));
    }
    mesh::from_service_payload(&response.encoding, response.data).map_err(MeshError::Failed)
}

async fn call_control(
    control: &Client<ClientControl::Service>,
    client_id: String,
    acquire: bool,
) -> Option<ClientControl::Response> {
    let request = ClientControl::Request { client_id, acquire };
    timeout(SERVICE_TIMEOUT, control.request(&request).ok()?)
        .await
        .ok()?
        .ok()
}

async fn refresh_routes(
    list: Client<ListControllers::Service>,
    routes: watch::Sender<Vec<ControllerRoute>>,
) {
    let mut tick = tokio::time::interval(ROUTE_REFRESH);
    loop {
        tick.tick().await;
        if let Some(fresh) = list_routes(&list).await {
            routes.send_if_modified(|current| {
                let changed = *current != fresh;
                *current = fresh;
                changed
            });
        }
    }
}

async fn list_routes(list: &Client<ListControllers::Service>) -> Option<Vec<ControllerRoute>> {
    let request = ListControllers::Request::default();
    let response = timeout(SERVICE_TIMEOUT, list.request(&request).ok()?)
        .await
        .ok()?
        .ok()?;
    Some(routes_from(response.controller.iter().map(|c| {
        LoadedController {
            name: &c.name,
            state: &c.state,
            kind: &c.type_,
            claimed_interfaces: &c.claimed_interfaces,
        }
    })))
}

async fn forward_targets(mut trajectories: Trajectories) {
    let mut targets = trajectories.link.targets.subscribe();
    while targets.changed().await.is_ok() {
        let frame = trajectories
            .link
            .active_target(targets.borrow_and_update().as_ref());
        if let Some(frame) = frame {
            trajectories.publish(&frame).await;
        }
    }
}

struct Trajectories {
    link: RobotLink,
    routes: watch::Receiver<Vec<ControllerRoute>>,
    node: NodeHandle,
    publishers: HashMap<String, TrajectoryPublisher>,
}

impl Trajectories {
    fn new(
        link: RobotLink,
        routes: watch::Receiver<Vec<ControllerRoute>>,
        node: NodeHandle,
    ) -> Self {
        Self {
            link,
            routes,
            node,
            publishers: HashMap::new(),
        }
    }

    async fn publish(&mut self, frame: &JointFrame) -> bool {
        let joint_order = self.link.joint_names.borrow().clone();
        let routes = self.routes.borrow().clone();
        let mut reached_all = !routes.is_empty();
        for route in &routes {
            reached_all &= self
                .publish_on(route, &joint_order, frame)
                .await
                .unwrap_or(false);
        }
        reached_all
    }

    async fn publish_on(
        &mut self,
        route: &ControllerRoute,
        joint_order: &[String],
        frame: &JointFrame,
    ) -> Option<bool> {
        let positions = positions_for(route, joint_order, &frame.joints)?;
        if !self.publishers.contains_key(&route.topic) {
            let publisher = create_publisher(&self.node, &route.topic).await?;
            self.publishers.insert(route.topic.clone(), publisher);
        }
        let publisher = &self.publishers[&route.topic];
        let received = publisher.get_inter_process_subscription_count().ok()? > 0;
        let sent = publisher.publish(&trajectory(route, positions, frame.duration_ms));
        Some(received && sent.is_ok())
    }

    async fn hold_before_control(&mut self) -> bool {
        timeout(HOLD_TIMEOUT, self.hold_measured())
            .await
            .unwrap_or(false)
    }

    async fn hold_measured(&mut self) -> bool {
        let mut rounds = 0;
        while rounds < HOLD_ROUNDS {
            if !self.link.active_client.borrow().is_empty() {
                return true;
            }
            let Ok(measured) = self.link.states.subscribe().recv().await else {
                return false;
            };
            let hold = JointFrame {
                duration_ms: HOLD_STEP_MS,
                ..measured
            };
            let known = hold.joints.iter().all(|joint| joint.is_finite());
            if known && self.publish(&hold).await {
                rounds += 1;
            }
            sleep(HOLD_PERIOD).await;
        }
        sleep(HOLD_SETTLE).await;
        true
    }
}

async fn create_publisher(node: &NodeHandle, topic: &str) -> Option<TrajectoryPublisher> {
    let topic = topic.to_owned();
    node.run(move |node| node.create_publisher(&topic, QosProfile::default()))
        .await?
        .ok()
}

fn trajectory(route: &ControllerRoute, positions: Vec<f64>, duration_ms: u16) -> JointTrajectory {
    let time_from_start = RosDuration {
        sec: i32::from(duration_ms / 1000),
        nanosec: u32::from(duration_ms % 1000) * 1_000_000,
    };
    JointTrajectory {
        joint_names: route.joints.clone(),
        points: vec![JointTrajectoryPoint {
            positions,
            time_from_start,
            ..Default::default()
        }],
        ..Default::default()
    }
}
