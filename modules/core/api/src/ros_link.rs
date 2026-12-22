use std::time::Duration;

use futures_util::{Stream, StreamExt, stream};
use r2r::controller_manager_msgs::srv::{ListControllers, ListHardwareInterfaces};
use r2r::lucy_msgs::srv::{ClientControl, GetMesh};
use r2r::sensor_msgs::msg::JointState;
use r2r::std_msgs::msg::{Int32, String as RosString};
use r2r::{Client, Node, Publisher, QosProfile};
use tokio::sync::{mpsc, watch};
use tokio::time::timeout;

use crate::controllers::{ControllerRoute, LoadedController, routes_from};
use crate::frame::JointFrame;
use crate::journal::Caller;
use crate::mesh::{self, Mesh, MeshError, MeshRequest};
use crate::robot::{ControlReply, DelegationRequest, Request, RobotLink};
use crate::ros_node::NodeHandle;
use crate::trajectories::{InterfaceClient, Trajectories};

const SERVICE_TIMEOUT: Duration = Duration::from_secs(2);
const HEARTBEAT_PERIOD: Duration = Duration::from_secs(1);
const ROUTE_REFRESH: Duration = Duration::from_secs(2);
const CONTROL_UNANSWERED: &str = "the client registry did not answer";
const HOLD_UNCONFIRMED: &str =
    "the robot's current position could not be sent to its controllers, try again";
const MESH_TIMEOUT: Duration = Duration::from_secs(30);
/// The services QoS keeps the last 10 replies: more calls at once lose some.
const MESHES_IN_FLIGHT: usize = 8;
const MESH_UNANSWERED: &str = "/mesh/get did not answer";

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
    let description = node.subscribe::<RosString>("/robot_description", latched.clone())?;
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
    let interfaces = node.create_client::<ListHardwareInterfaces::Service>(
        "/controller_manager/list_hardware_interfaces",
        QosProfile::services_default(),
    )?;
    let socket_count = node.create_publisher::<Int32>("/lucy/socket_count", latched)?;
    let meshes =
        node.create_client::<GetMesh::Service>("/mesh/get", QosProfile::services_default())?;
    let node = NodeHandle::spin(node);
    let (routes_tx, routes) = watch::channel(Vec::new());
    tokio::spawn(forward_joint_states(link.clone(), joint_states));
    tokio::spawn(track_description(link.clone(), description));
    tokio::spawn(track_active_client(link.clone(), active_client));
    tokio::spawn(record_control_changes(link.clone()));
    tokio::spawn(send_heartbeats(link.clone(), heartbeat));
    tokio::spawn(handle_requests(
        link.clone(),
        requests.control,
        control,
        interfaces,
        goodbye,
        Trajectories::new(link.clone(), routes.clone(), node.clone()),
    ));
    tokio::spawn(publish_socket_count(link.sockets.subscribe(), socket_count));
    tokio::spawn(serve_meshes(meshes, requests.meshes));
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

async fn track_description(
    link: RobotLink,
    mut descriptions: impl Stream<Item = RosString> + Unpin,
) {
    while let Some(description) = descriptions.next().await {
        link.description.send_if_modified(|current| {
            let changed = *current != description.data;
            *current = description.data;
            changed
        });
    }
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
        let clients: Vec<String> = link.clients.lock().keys().cloned().collect();
        for data in clients {
            let _ = heartbeat.publish(&RosString { data });
        }
    }
}

async fn handle_requests(
    link: RobotLink,
    mut requests: mpsc::UnboundedReceiver<Request>,
    control: Client<ClientControl::Service>,
    interfaces: InterfaceClient,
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
                if acquire && !trajectories.hold_before_control(&interfaces).await {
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
    client: Client<GetMesh::Service>,
    mut requests: mpsc::UnboundedReceiver<MeshRequest>,
) {
    stream::poll_fn(move |cx| requests.poll_recv(cx))
        .for_each_concurrent(MESHES_IN_FLIGHT, |request| async {
            if request.reply.is_closed() {
                return;
            }
            let mesh = fetch_mesh(&client, request.path, request.quality).await;
            let _ = request.reply.send(mesh);
        })
        .await;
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
