// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use crate::Pose;
use crate::chain::Chain;
use crate::hold::hold_point;
use crate::limits::Limits;

pub struct Goal {
    pub joint_names: Vec<String>,
    pub positions: Vec<f64>,
    pub held_link: String,
}

#[derive(Debug)]
pub struct Path {
    pub poses: Vec<Pose>,
    pub stops_at: Option<String>,
    pub curved: bool,
}

fn held_path(goal: &Goal, urdf: &str, limits: &Limits, from: &Pose) -> Result<Path, String> {
    let ([name], [value]) = (goal.joint_names.as_slice(), goal.positions.as_slice()) else {
        return Err("a held link takes one joint and one position".into());
    };
    let chain = Chain::to_link(urdf, &goal.held_link)
        .ok_or_else(|| format!("no chain of joints leads to {}", goal.held_link))?;
    if !chain.moving().any(|joint| joint == name) {
        return Err(format!("{name} does not move {}", goal.held_link));
    }
    if let Some(joint) = chain.moving().find(|joint| !from.contains_key(*joint)) {
        return Err(format!("no trajectory controller drives {joint}"));
    }
    let point = chain.end(from).point;
    let held = hold_point(&chain, point, limits, from, name, *value);
    let mut poses = vec![from.clone()];
    poses.extend(held.path.into_iter().map(|pose| {
        from.keys()
            .map(|joint| {
                (
                    joint.clone(),
                    pose.get(joint).copied().unwrap_or(from[joint]),
                )
            })
            .collect::<Pose>()
    }));
    Ok(Path {
        poses,
        stops_at: (!held.reached).then(|| name.clone()),
        curved: true,
    })
}

fn waypoint_path(goal: &Goal, limits: &Limits, from: &Pose) -> Result<Path, String> {
    let width = goal.joint_names.len();
    if width == 0 || goal.positions.is_empty() || !goal.positions.len().is_multiple_of(width) {
        return Err("positions must hold one value per joint for each point".into());
    }
    let mut poses = vec![from.clone()];
    for point in goal.positions.chunks(width) {
        let mut pose = poses[poses.len() - 1].clone();
        for (name, &value) in goal.joint_names.iter().zip(point) {
            let value = limits
                .get(name)
                .map_or(value, |l| value.clamp(l.min, l.max));
            *pose
                .get_mut(name)
                .ok_or_else(|| format!("unknown joint {name}"))? = value;
        }
        poses.push(pose);
    }
    Ok(Path {
        poses,
        stops_at: None,
        curved: false,
    })
}

pub fn path_of(goal: &Goal, urdf: &str, limits: &Limits, from: &Pose) -> Result<Path, String> {
    for name in &goal.joint_names {
        if !from.contains_key(name) {
            return Err(format!("no trajectory controller drives {name}"));
        }
    }
    if !goal.positions.iter().all(|value| value.is_finite()) {
        return Err("positions must be numbers".into());
    }
    match goal.held_link.is_empty() {
        true => waypoint_path(goal, limits, from),
        false => held_path(goal, urdf, limits, from),
    }
}
