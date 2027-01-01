// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::{BTreeMap, BTreeSet};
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
const REACHED_RAD: f64 = 0.06;

struct Reading {
    at: Instant,
    reference: f64,
    measured: Option<f64>,
}

#[derive(Default)]
pub struct References(BTreeMap<String, Reading>);

impl References {
    pub fn record(&mut self, state: JointTrajectoryControllerState) {
        let now = Instant::now();
        let measured = state.feedback.positions;
        let joints = state.joint_names.into_iter().zip(state.reference.positions);
        for (i, (name, reference)) in joints.enumerate() {
            let reading = Reading {
                at: now,
                reference,
                measured: measured.get(i).copied(),
            };
            self.0.insert(name, reading);
        }
    }

    pub fn pose(&self, routes: &[ControllerRoute]) -> Option<Pose> {
        routes
            .iter()
            .flat_map(|route| &route.joints)
            .map(|joint| Some((joint.clone(), self.fresh(joint)?.reference)))
            .collect()
    }

    fn fresh(&self, joint: &str) -> Option<&Reading> {
        self.0
            .get(joint)
            .filter(|reading| reading.at.elapsed() < STALE)
    }

    pub fn lagging(&self, target: &Pose, moved: &BTreeSet<String>) -> Option<Option<String>> {
        for joint in moved {
            let measured = self.fresh(joint)?.measured?;
            if (measured - target[joint]).abs() > REACHED_RAD {
                return Some(Some(joint.clone()));
            }
        }
        Some(None)
    }
}

pub type ListClient = r2r::Client<ListControllers::Service>;

pub async fn routes(list: &ListClient) -> Option<Vec<ControllerRoute>> {
    let pending = list.request(&ListControllers::Request::default()).ok()?;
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

pub struct Controllers {
    pub publishers: BTreeMap<String, Publisher<JointTrajectory>>,
    pub node: crate::server::SharedNode,
}

impl Controllers {
    pub fn prepare(&mut self, routes: &[ControllerRoute]) -> r2r::Result<()> {
        for route in routes {
            if !self.publishers.contains_key(&route.topic) {
                let publisher = self
                    .node
                    .lock()
                    .unwrap()
                    .create_publisher(&route.topic, QosProfile::default())?;
                self.publishers.insert(route.topic.clone(), publisher);
            }
        }
        Ok(())
    }

    pub fn send(&mut self, routes: &[ControllerRoute], points: &[Point]) -> r2r::Result<()> {
        self.prepare(routes)?;
        for route in routes {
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
