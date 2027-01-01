// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::BTreeMap;
use std::time::{Duration, Instant};

use lucy_api::controllers::{ControllerRoute, LoadedController, routes_from};
use lucy_planner::Pose;
use lucy_planner::run::Point;
use r2r::builtin_interfaces::msg::Duration as RosDuration;
use r2r::control_msgs::msg::JointTrajectoryControllerState;
use r2r::controller_manager_msgs::srv::ListControllers;
use r2r::trajectory_msgs::msg::{JointTrajectory, JointTrajectoryPoint};
use r2r::{Publisher, QosProfile};

const STALE: Duration = Duration::from_secs(1);
const ANSWER: Duration = Duration::from_secs(2);

#[derive(Default)]
pub struct References(BTreeMap<String, (Instant, f64)>);

impl References {
    pub fn record(&mut self, state: JointTrajectoryControllerState) {
        let now = Instant::now();
        for (name, position) in state.joint_names.into_iter().zip(state.reference.positions) {
            self.0.insert(name, (now, position));
        }
    }

    pub fn pose(&self, routes: &[ControllerRoute]) -> Option<Pose> {
        routes
            .iter()
            .flat_map(|route| &route.joints)
            .map(|joint| {
                let (at, position) = self.0.get(joint)?;
                (at.elapsed() < STALE).then(|| (joint.clone(), *position))
            })
            .collect()
    }
}

pub struct Controllers {
    pub list: r2r::Client<ListControllers::Service>,
    pub publishers: BTreeMap<String, Publisher<JointTrajectory>>,
    pub node: crate::server::SharedNode,
}

impl Controllers {
    pub async fn routes(&self) -> Option<Vec<ControllerRoute>> {
        let pending = self
            .list
            .request(&ListControllers::Request::default())
            .ok()?;
        let answer = tokio::time::timeout(ANSWER, pending).await.ok()?.ok()?;
        Some(routes_from(answer.controller.iter().map(|c| {
            LoadedController {
                name: &c.name,
                state: &c.state,
                kind: &c.type_,
                claimed_interfaces: &c.claimed_interfaces,
            }
        })))
    }

    pub fn send(&mut self, routes: &[ControllerRoute], points: &[Point]) -> r2r::Result<()> {
        for route in routes {
            if !self.publishers.contains_key(&route.topic) {
                let publisher = self
                    .node
                    .lock()
                    .unwrap()
                    .create_publisher(&route.topic, QosProfile::default())?;
                self.publishers.insert(route.topic.clone(), publisher);
            }
            self.publishers[&route.topic].publish(&trajectory(route, points))?;
        }
        Ok(())
    }
}

fn trajectory(route: &ControllerRoute, points: &[Point]) -> JointTrajectory {
    JointTrajectory {
        joint_names: route.joints.clone(),
        points: points
            .iter()
            .map(|point| JointTrajectoryPoint {
                positions: route.joints.iter().map(|j| point.pose[j]).collect(),
                time_from_start: RosDuration {
                    sec: point.after_s as i32,
                    nanosec: (point.after_s.fract() * 1e9) as u32,
                },
                ..Default::default()
            })
            .collect(),
        ..Default::default()
    }
}
