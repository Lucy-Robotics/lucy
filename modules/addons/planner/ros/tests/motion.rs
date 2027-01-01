// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

mod common;

use common::{limits, pose, urdf};
use lucy_planner::chain::Chain;
use lucy_planner::limits::Speeds;
use lucy_planner::motion::{Goal, path_of};
use lucy_planner::profile::Profile;

const STEP: f64 = 0.01;

fn goal(names: &[&str], positions: &[f64], held_link: &str) -> Goal {
    Goal {
        joint_names: names.iter().map(|&n| n.to_owned()).collect(),
        positions: positions.to_vec(),
        held_link: held_link.to_owned(),
    }
}

#[test]
fn a_goal_is_reached_from_rest_to_rest_within_the_speed_asked_for() {
    let from = pose([0.0; 5]);
    let path = path_of(
        &goal(&["Pitch", "Elbow"], &[1.0, -0.5], ""),
        &urdf(),
        &limits(),
        &from,
    )
    .unwrap();
    let profile = Profile::new(&path, 0.5, &Speeds::new()).unwrap();
    let mut previous = profile.pose(0.0);
    assert_eq!(previous, from);
    for i in 1..=(profile.duration() / STEP) as usize + 1 {
        let next = profile.pose(i as f64 * STEP);
        assert!((next["Pitch"] - previous["Pitch"]).abs() <= 0.5 * STEP + 1e-9);
        previous = next;
    }
    assert!((previous["Pitch"] - 1.0).abs() < 1e-9);
    assert!((previous["Elbow"] + 0.5).abs() < 1e-9);
    assert!(profile.pose(STEP)["Pitch"] < 0.001);
}

#[test]
fn braking_ends_at_rest_on_the_same_path() {
    let from = pose([0.0; 5]);
    let path = path_of(&goal(&["Pitch"], &[1.5], ""), &urdf(), &limits(), &from).unwrap();
    let profile = Profile::new(&path, 0.8, &Speeds::new()).unwrap();
    let braked = profile.braked(1.0).unwrap();
    assert_eq!(braked.pose(0.0), profile.pose(1.0));
    let end = braked.pose(braked.duration())["Pitch"];
    assert!(end > profile.pose(1.0)["Pitch"] && end < 1.5);
    assert!((braked.pose(braked.duration() + 1.0)["Pitch"] - end).abs() < 1e-9);
}

#[test]
fn a_held_goal_keeps_the_tool_in_place_at_every_moment() {
    let from = pose([0.0, -0.3, 0.4, 0.5, 0.0]);
    let chain = Chain::to_link(&urdf(), "tcp").unwrap();
    let point = chain.end(&from).point;
    let path = path_of(&goal(&["Pitch"], &[0.0], "tcp"), &urdf(), &limits(), &from).unwrap();
    let profile = Profile::new(&path, 0.8, &Speeds::new()).unwrap();
    for i in 0..=(profile.duration() / STEP) as usize + 1 {
        assert!((chain.end(&profile.pose(i as f64 * STEP)).point - point).norm() < 1e-3);
    }
}

#[test]
fn a_goal_for_a_joint_no_controller_drives_is_refused() {
    let refused = path_of(
        &goal(&["Neck"], &[1.0], ""),
        &urdf(),
        &limits(),
        &pose([0.0; 5]),
    );
    assert_eq!(refused.unwrap_err(), "no trajectory controller drives Neck");
}

#[test]
fn a_position_that_is_not_a_number_is_refused() {
    let goal = goal(&["Pitch"], &[f64::NAN], "");
    let refused = path_of(&goal, &urdf(), &limits(), &pose([0.0; 5]));
    assert_eq!(refused.unwrap_err(), "positions must be numbers");
}
