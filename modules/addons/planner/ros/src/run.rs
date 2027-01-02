// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::BTreeSet;

use crate::Pose;
use crate::limits::{Limits, speeds_of};
use crate::motion::{Goal, path_of};
use crate::profile::Profile;

const DEFAULT_VELOCITY: f64 = 0.8;
const MAX_VELOCITY: f64 = 2.0;
const POINT_SPACING_S: f64 = 0.05;
const POINTS: u32 = 4;

pub struct Point {
    pub after_s: f64,
    pub pose: Pose,
}

pub struct Run {
    profile: Profile,
    started_s: f64,
    pub moved: BTreeSet<String>,
    pub blocked_joint: Option<String>,
}

impl Run {
    pub fn start(
        goal: &Goal,
        max_velocity: f64,
        urdf: &str,
        limits: &Limits,
        from: &Pose,
        now_s: f64,
    ) -> Result<Self, String> {
        let path = path_of(goal, urdf, limits, from)?;
        let moved = from
            .keys()
            .filter(|name| path.poses.iter().any(|p| p[*name] != from[*name]))
            .cloned()
            .collect();
        let velocity = match max_velocity > 0.0 {
            true => max_velocity.min(MAX_VELOCITY),
            false => DEFAULT_VELOCITY,
        };
        let speeds = speeds_of(urdf).map_err(|e| e.to_string())?;
        Ok(Self {
            profile: Profile::new(&path, velocity, &speeds).map_err(|e| format!("{e:?}"))?,
            started_s: now_s,
            moved,
            blocked_joint: path.stops_at,
        })
    }

    pub fn pose(&self, now_s: f64) -> Pose {
        self.profile.pose(now_s - self.started_s)
    }

    pub fn progress(&self, now_s: f64) -> f64 {
        self.profile.progress(now_s - self.started_s)
    }

    pub fn is_over(&self, now_s: f64) -> bool {
        now_s - self.started_s >= self.profile.duration()
    }

    fn points(&self, now_s: f64, count: u32) -> Vec<Point> {
        (1..=count)
            .map(|i| {
                let after_s = f64::from(i) * POINT_SPACING_S;
                Point {
                    after_s,
                    pose: self.pose(now_s + after_s),
                }
            })
            .collect()
    }

    pub fn horizon(&self, now_s: f64) -> Vec<Point> {
        self.points(now_s, POINTS)
    }

    pub fn stop(&mut self, now_s: f64) -> Result<Vec<Point>, String> {
        self.brake(now_s)?;
        let count = (self.profile.duration() / POINT_SPACING_S).ceil().max(1.0);
        Ok(self.points(now_s, count as u32))
    }

    pub fn brake(&mut self, now_s: f64) -> Result<(), String> {
        self.profile = self
            .profile
            .braked(now_s - self.started_s)
            .map_err(|e| format!("{e:?}"))?;
        self.started_s = now_s;
        Ok(())
    }
}
