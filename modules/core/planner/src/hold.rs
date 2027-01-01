// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use nalgebra::{Matrix3, Point3};

use crate::Pose;
use crate::chain::Chain;
use crate::limits::Limits;

pub const MAX_STEP_RAD: f64 = 0.04;
const MIN_STEP_RAD: f64 = 0.002;
const POSE_TOLERANCE_M: f64 = 1e-4;
const BETWEEN_TOLERANCE_M: f64 = 5e-4;
const MAX_ITERATIONS: usize = 30;
const DAMPING: f64 = 1e-6;

pub struct Held {
    pub path: Vec<Pose>,
    pub reached: bool,
}

fn solve(
    chain: &Chain,
    start: Pose,
    point: Point3<f64>,
    mut free: Vec<String>,
    limits: &Limits,
) -> Option<Pose> {
    let mut pose = start;
    for _ in 0..MAX_ITERATIONS {
        let end = chain.end(&pose);
        let error = point - end.point;
        if error.norm() < POSE_TOLERANCE_M {
            return Some(pose);
        }
        let gram = free
            .iter()
            .fold(Matrix3::identity() * DAMPING, |sum, name| {
                sum + end.speeds[name] * end.speeds[name].transpose()
            });
        let pull = gram.try_inverse()? * error;
        let changes: Vec<(String, f64)> = free
            .iter()
            .map(|name| (name.clone(), end.speeds[name].dot(&pull)))
            .collect();
        let mut past = Vec::new();
        for (name, change) in &changes {
            let limit = limits[name];
            let next = pose[name] + change;
            if next < limit.min || next > limit.max {
                pose.insert(name.clone(), next.clamp(limit.min, limit.max));
                past.push(name.clone());
            }
        }
        if past.is_empty() {
            for (name, change) in changes {
                *pose.get_mut(&name)? += change;
            }
        } else {
            free.retain(|name| !past.contains(name));
        }
    }
    None
}

fn halfway(a: &Pose, b: &Pose) -> Pose {
    a.iter()
        .map(|(name, value)| (name.clone(), (value + b[name]) / 2.0))
        .collect()
}

pub fn hold_point(
    chain: &Chain,
    point: Point3<f64>,
    limits: &Limits,
    from: &Pose,
    name: &str,
    value: f64,
) -> Held {
    let moving: Vec<String> = chain
        .moving()
        .filter(|joint| limits.contains_key(*joint))
        .map(str::to_owned)
        .collect();
    let free: Vec<String> = moving.iter().filter(|j| *j != name).cloned().collect();
    let mut pose = from.clone();
    for joint in chain.moving() {
        pose.entry(joint.to_owned()).or_insert(0.0);
    }
    let mut path = Vec::new();
    let Some(limit) = limits.get(name).filter(|_| pose.contains_key(name)) else {
        return Held {
            path,
            reached: false,
        };
    };
    let goal = value.clamp(limit.min, limit.max);
    let mut step = MAX_STEP_RAD;
    while pose[name] != goal {
        let gap = goal - pose[name];
        let asked = match gap.abs() <= step {
            true => goal,
            false => pose[name] + gap.signum() * step,
        };
        let mut start = pose.clone();
        start.insert(name.to_owned(), asked);
        let smooth = solve(chain, start, point, free.clone(), limits).filter(|next| {
            moving
                .iter()
                .all(|j| (next[j] - pose[j]).abs() <= MAX_STEP_RAD + 1e-9)
                && (chain.end(&halfway(&pose, next)).point - point).norm() < BETWEEN_TOLERANCE_M
        });
        match smooth {
            Some(next) => {
                path.push(next.clone());
                pose = next;
                step = (step * 2.0).min(MAX_STEP_RAD);
            }
            None => {
                step /= 2.0;
                if step < MIN_STEP_RAD {
                    return Held {
                        path,
                        reached: false,
                    };
                }
            }
        }
    }
    Held {
        path,
        reached: true,
    }
}
