// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::time::Instant;

use lucy_api::controllers::ControllerRoute;
use lucy_planner::Pose;
use lucy_planner::limits::{Limits, limits_of};
use lucy_planner::motion::{Goal, path_of};
use lucy_planner::run::Run;
use r2r::ActionServerGoal;
use r2r::lucy_msgs::action::MoveJoints;
use r2r::lucy_msgs::srv::PlanMove;
use r2r::uuid::Uuid;

use crate::arm::{Controllers, References};

const NOBODY: &str = "nobody holds control of the robot";
const SETTLE_S: f64 = 1.0;

type Handle = ActionServerGoal<MoveJoints::Action>;

enum Ending {
    Reached,
    Cancelled,
    Replaced,
}

pub struct Motion {
    run: Run,
    routes: Vec<ControllerRoute>,
    handle: Handle,
    ending: Ending,
    over_since: Option<f64>,
}

pub struct Planner {
    pub epoch: Instant,
    pub controllers: Controllers,
    pub references: References,
    pub routes: Vec<ControllerRoute>,
    pub urdf: String,
    pub client: String,
    pub motion: Option<Motion>,
    pub next: Option<(Handle, MoveJoints::Goal)>,
}

fn result(success: bool, message: &str) -> MoveJoints::Result {
    MoveJoints::Result {
        success,
        message: message.to_owned(),
    }
}

impl Planner {
    fn now(&self) -> f64 {
        self.epoch.elapsed().as_secs_f64()
    }

    fn start(&mut self, mut handle: Handle, goal: MoveJoints::Goal) {
        match self.plan(&goal) {
            Ok((run, routes)) => {
                self.motion = Some(Motion {
                    run,
                    routes,
                    handle,
                    ending: Ending::Reached,
                    over_since: None,
                });
            }
            Err(message) => {
                let _ = handle.abort(result(false, &message));
            }
        }
    }

    fn plan(&self, goal: &MoveJoints::Goal) -> Result<(Run, Vec<ControllerRoute>), String> {
        if self.client.is_empty() {
            return Err(NOBODY.into());
        }
        if self.routes.is_empty() {
            return Err("the controllers do not answer".into());
        }
        let (from, limits) = self.inputs(&self.routes)?;
        let asked = Goal {
            joint_names: goal.joint_names.clone(),
            positions: goal.positions.clone(),
            held_link: goal.held_link.clone(),
        };
        let run = Run::start(
            &asked,
            goal.max_velocity,
            &self.urdf,
            &limits,
            &from,
            self.now(),
        )?;
        let routes = self
            .routes
            .iter()
            .filter(|route| route.joints.iter().any(|j| run.moved.contains(j)))
            .cloned()
            .collect();
        Ok((run, routes))
    }

    fn inputs(&self, routes: &[ControllerRoute]) -> Result<(Pose, Limits), String> {
        let from = self
            .references
            .pose(routes)
            .ok_or("the controllers do not say where the joints are")?;
        let limits = limits_of(&self.urdf).map_err(|_| "there is no robot description yet")?;
        Ok((from, limits))
    }

    pub fn preview(&self, asked: &PlanMove::Request) -> PlanMove::Response {
        let goal = Goal {
            joint_names: asked.joint_names.clone(),
            positions: asked.positions.clone(),
            held_link: asked.held_link.clone(),
        };
        let planned = self.inputs(&self.routes).and_then(|(from, limits)| {
            let path = path_of(&goal, &self.urdf, &limits, &from)?;
            let end = path.poses.last().cloned().unwrap_or(from);
            Ok((end, path.stops_at))
        });
        match planned {
            Ok((end, stops_at)) => {
                let (joint_names, positions) = end.into_iter().unzip();
                PlanMove::Response {
                    success: true,
                    message: String::new(),
                    joint_names,
                    positions,
                    blocked_joint: stops_at.unwrap_or_default(),
                }
            }
            Err(message) => PlanMove::Response {
                message,
                ..Default::default()
            },
        }
    }

    pub fn abort(&mut self, message: &str) {
        if let Some(mut motion) = self.motion.take() {
            if let Ok(points) = motion.run.stop(self.now()) {
                let _ = self.controllers.send(&motion.routes, &points);
            }
            let _ = motion.handle.abort(result(false, message));
        }
        if let Some((mut handle, _)) = self.next.take() {
            let _ = handle.abort(result(false, message));
        }
    }

    fn brake(&mut self, ending: Ending) {
        let now = self.now();
        let Some(motion) = &mut self.motion else {
            return;
        };
        motion.ending = ending;
        if let Err(message) = motion.run.brake(now) {
            self.abort(&message);
        }
    }

    pub fn cancel(&mut self, goal: Uuid) {
        if self
            .next
            .as_ref()
            .is_some_and(|(handle, _)| handle.uuid == goal)
        {
            if let Some((mut handle, _)) = self.next.take() {
                let _ = handle.cancel(result(false, "cancelled"));
            }
        } else if self.motion.as_ref().is_some_and(|m| m.handle.uuid == goal) {
            self.brake(Ending::Cancelled);
        }
    }

    pub fn discover(&mut self, routes: Vec<ControllerRoute>) -> r2r::Result<()> {
        self.controllers.prepare(&routes)?;
        self.routes = routes;
        Ok(())
    }

    pub fn queue(&mut self, handle: Handle, goal: MoveJoints::Goal) {
        if self.motion.is_none() {
            return self.start(handle, goal);
        }
        if let Some((mut dropped, _)) = self.next.replace((handle, goal)) {
            let _ = dropped.abort(result(false, "replaced by a newer goal"));
        }
        self.brake(Ending::Replaced);
    }

    pub fn tick(&mut self) {
        let now = self.now();
        let Some(motion) = &mut self.motion else {
            return;
        };
        if let Err(error) = self
            .controllers
            .send(&motion.routes, &motion.run.horizon(now))
        {
            return self.abort(&error.to_string());
        }
        let (joint_names, positions) = motion.run.pose(now).into_iter().unzip();
        let _ = motion.handle.publish_feedback(MoveJoints::Feedback {
            joint_names,
            positions,
            progress: motion.run.progress(now),
            blocked_joint: motion.run.blocked_joint.clone().unwrap_or_default(),
        });
        if !motion.run.is_over(now) {
            return;
        }
        let mut lagging = None;
        if matches!(motion.ending, Ending::Reached) && motion.run.blocked_joint.is_none() {
            let over_since = *motion.over_since.get_or_insert(now);
            match self
                .references
                .lagging(&motion.run.pose(now), &motion.run.moved)
            {
                None => return self.abort("the controllers stopped saying where the joints are"),
                Some(Some(_)) if now - over_since < SETTLE_S => return,
                Some(joint) => lagging = joint,
            }
        }
        let Some(mut motion) = self.motion.take() else {
            return;
        };
        let _ = match (motion.ending, motion.run.blocked_joint) {
            (Ending::Cancelled, _) => motion.handle.cancel(result(false, "cancelled")),
            (Ending::Replaced, _) => motion
                .handle
                .abort(result(false, "replaced by a newer goal")),
            (Ending::Reached, Some(joint)) => {
                let message = format!("{joint} cannot go further");
                motion.handle.succeed(result(false, &message))
            }
            (Ending::Reached, None) => match lagging {
                Some(joint) => {
                    let message = format!("{joint} did not reach its target");
                    motion.handle.succeed(result(false, &message))
                }
                None => motion.handle.succeed(result(true, "")),
            },
        };
        if let Some((handle, goal)) = self.next.take() {
            self.start(handle, goal);
        }
    }
}
