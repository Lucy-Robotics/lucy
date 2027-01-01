use std::collections::HashMap;
use std::sync::atomic::Ordering;
use std::time::Duration;

use r2r::builtin_interfaces::msg::Duration as RosDuration;
use r2r::controller_manager_msgs::srv::ListHardwareInterfaces;
use r2r::trajectory_msgs::msg::{JointTrajectory, JointTrajectoryPoint};
use r2r::{Client, Publisher, QosProfile};
use tokio::sync::watch;
use tokio::time::{sleep, timeout};

use crate::controllers::{ControllerRoute, positions_for};
use crate::frame::JointFrame;
use crate::robot::RobotLink;
use crate::ros_node::NodeHandle;

const HOLD_STEP_MS: u16 = 100;
const HOLD_PERIOD: Duration = Duration::from_millis(50);
const HOLD_ROUNDS: usize = 6;
const HOLD_SETTLE: Duration = Duration::from_millis(150);
const HOLD_TIMEOUT: Duration = Duration::from_secs(2);
const LARGEST_SAG_RAD: f32 = 0.05;

type TrajectoryPublisher = Publisher<JointTrajectory>;
pub type InterfaceClient = Client<ListHardwareInterfaces::Service>;

pub struct Trajectories {
    pub link: RobotLink,
    routes: watch::Receiver<Vec<ControllerRoute>>,
    node: NodeHandle,
    publishers: HashMap<String, TrajectoryPublisher>,
}

impl Trajectories {
    pub fn new(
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

    pub async fn publish(&mut self, frame: &JointFrame) -> bool {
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
        let readers = publisher.get_inter_process_subscription_count().ok()?;
        let is_read_by_controller = readers > self.node.own_readers_of(&route.topic);
        let sent = publisher.publish(&trajectory(route, positions, frame.duration_ms));
        Some(is_read_by_controller && sent.is_ok())
    }

    pub async fn hold_before_control(&mut self, interfaces: &InterfaceClient) -> bool {
        timeout(HOLD_TIMEOUT, async {
            let no_routes = self.routes.borrow().is_empty();
            (no_routes && drives_nothing(interfaces).await) || self.hold(None).await
        })
        .await
        .unwrap_or(false)
    }

    pub async fn hold_for_takeover(&mut self) {
        if self.routes.borrow().is_empty() {
            return;
        }
        let commanded = self.link.active_target(self.link.targets.borrow().as_ref());
        self.link.is_handing_over.store(true, Ordering::SeqCst);
        let _ = timeout(HOLD_TIMEOUT, async {
            let mut pose = self.measured().await?;
            if let Some(commanded) = commanded.filter(|c| c.joints.len() == pose.joints.len()) {
                pose.joints = resting_pose(&commanded.joints, &pose.joints);
            }
            self.hold(Some(pose)).await.then_some(())
        })
        .await;
    }

    async fn measured(&mut self) -> Option<JointFrame> {
        self.link.states.subscribe().recv().await.ok()
    }

    async fn hold(&mut self, pose: Option<JointFrame>) -> bool {
        let mut rounds = 0;
        while rounds < HOLD_ROUNDS {
            let pose = match &pose {
                Some(pose) => pose.clone(),
                None if !self.link.active_client.borrow().is_empty() => return true,
                None => match self.measured().await {
                    Some(measured) => measured,
                    None => return false,
                },
            };
            let hold = JointFrame {
                duration_ms: HOLD_STEP_MS,
                ..pose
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

fn resting_pose(commanded: &[f32], measured: &[f32]) -> Vec<f32> {
    let joints = commanded.iter().zip(measured);
    joints
        .map(|(&goal, &at)| match (goal - at).abs() > LARGEST_SAG_RAD {
            true => at,
            false => goal,
        })
        .collect()
}

async fn drives_nothing(interfaces: &InterfaceClient) -> bool {
    let Ok(answer) = interfaces.request(&ListHardwareInterfaces::Request::default()) else {
        return false;
    };
    answer
        .await
        .is_ok_and(|hardware| hardware.command_interfaces.is_empty())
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
