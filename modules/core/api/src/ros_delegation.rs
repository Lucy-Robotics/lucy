use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use futures_util::{Stream, StreamExt};
use r2r::std_srvs::srv::SetBool;
use r2r::trajectory_msgs::msg::JointTrajectory;
use r2r::{Client, QosProfile};
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::mpsc;
use tokio::time::timeout;

use crate::delegation::{duration_ms, frame_for, micros, read_at};
use crate::journal::Caller;
use crate::robot::{Delegation, DelegationRequest, RobotLink, Target};
use crate::ros_node::NodeHandle;
use crate::routes::RouteTable;

const FOLLOW_TIMEOUT: Duration = Duration::from_secs(2);
const NOT_IN_CONTROL: &str = "only the client in control can delegate";
const NOT_OFFERED: &str = "no installed module offers this delegation";

type Follows = Arc<HashMap<String, (String, Client<SetBool::Service>)>>;

pub fn start(
    node: NodeHandle,
    link: RobotLink,
    routes: Arc<RouteTable>,
    requests: mpsc::UnboundedReceiver<DelegationRequest>,
) {
    tokio::spawn(async move {
        let mut follows = HashMap::new();
        for route in &routes.delegate {
            let service = route.follow.clone();
            let topic = route.targets.clone();
            let client = node
                .run(move |n| {
                    n.create_client::<SetBool::Service>(&service, QosProfile::services_default())
                })
                .await
                .and_then(Result::ok);
            let targets = node
                .run(move |n| n.subscribe::<JointTrajectory>(&topic, QosProfile::default()))
                .await
                .and_then(Result::ok);
            if let (Some(client), Some(targets)) = (client, targets) {
                follows.insert(route.name.clone(), (route.follow.clone(), client));
                tokio::spawn(forward(link.clone(), route.name.clone(), targets));
            }
        }
        let follows: Follows = Arc::new(follows);
        tokio::spawn(end_on_control_loss(link.clone(), follows.clone()));
        serve(link, follows, requests).await;
    });
}

async fn serve(
    link: RobotLink,
    follows: Follows,
    mut requests: mpsc::UnboundedReceiver<DelegationRequest>,
) {
    while let Some(request) = requests.recv().await {
        let refused = match request.name {
            Some(name) => begin(&link, &follows, &request.client_id, &name).await,
            None => {
                end(&link, &follows, |d| d.client_id == request.client_id).await;
                String::new()
            }
        };
        let _ = request.reply.send(refused);
    }
}

async fn begin(link: &RobotLink, follows: &Follows, client_id: &str, name: &str) -> String {
    if !link.is_active(client_id) {
        return NOT_IN_CONTROL.into();
    }
    let Some((service, client)) = follows.get(name) else {
        return NOT_OFFERED.into();
    };
    end(link, follows, |_| true).await;
    if let Err(refused) = call_follow(service, client, true).await {
        return refused;
    }
    link.delegation.send_replace(Some(Delegation {
        client_id: client_id.to_owned(),
        name: name.to_owned(),
    }));
    if !link.is_active(client_id) {
        end(link, follows, |d| d.client_id == client_id).await;
        return NOT_IN_CONTROL.into();
    }
    String::new()
}

async fn end(link: &RobotLink, follows: &Follows, ends: impl Fn(&Delegation) -> bool) {
    let mut ended = None;
    link.delegation.send_if_modified(|current| {
        if current.as_ref().is_some_and(&ends) {
            ended = current.take();
            return true;
        }
        false
    });
    let Some(ended) = ended else { return };
    let caller = Caller {
        client: ended.client_id,
        ..Default::default()
    };
    link.journal
        .record(&caller, "delegation_ended", &ended.name, "");
    if let Some((service, client)) = follows.get(&ended.name) {
        let _ = call_follow(service, client, false).await;
    }
}

async fn end_on_control_loss(link: RobotLink, follows: Follows) {
    let mut active = link.active_client.subscribe();
    while active.changed().await.is_ok() {
        let holder = active.borrow_and_update().clone();
        end(&link, &follows, |d| d.client_id != holder).await;
    }
}

async fn call_follow(
    service: &str,
    client: &Client<SetBool::Service>,
    data: bool,
) -> Result<(), String> {
    let unanswered = || format!("{service} did not answer");
    let pending = client
        .request(&SetBool::Request { data })
        .map_err(|_| unanswered())?;
    let response = timeout(FOLLOW_TIMEOUT, pending)
        .await
        .map_err(|_| unanswered())?
        .map_err(|_| unanswered())?;
    if response.success {
        Ok(())
    } else {
        Err(response.message)
    }
}

async fn forward(
    link: RobotLink,
    name: String,
    mut targets: impl Stream<Item = JointTrajectory> + Unpin,
) {
    let mut states = link.states.subscribe();
    let mut measured: Vec<f32> = Vec::new();
    let mut measured_at = 0;
    loop {
        tokio::select! {
            state = states.recv() => match state {
                Ok(frame) => (measured, measured_at) = (frame.joints, frame.t_us),
                Err(RecvError::Lagged(_)) => {}
                Err(RecvError::Closed) => return,
            },
            target = targets.next() => {
                let Some(target) = target else { return };
                let Some(client_id) = link.delegated_to(&name) else { continue };
                let Some(point) = target.points.last() else { continue };
                let wait = duration_ms(point.time_from_start.sec, point.time_from_start.nanosec);
                let stamp = &target.header.stamp;
                let at = read_at(micros(stamp.sec, stamp.nanosec), measured_at);
                let order = link.joint_names.borrow().clone();
                if let Some(frame) = frame_for(&order, &target.joint_names, &point.positions, &measured, at, wait) {
                    link.targets.send_replace(Some(Target { client_id, frame }));
                }
            }
        }
    }
}
