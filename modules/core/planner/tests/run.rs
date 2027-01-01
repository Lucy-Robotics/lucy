// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

mod common;

use common::{limits, pose, urdf};
use lucy_planner::motion::Goal;
use lucy_planner::run::Run;

fn run(positions: &[f64], max_velocity: f64) -> Run {
    let goal = Goal {
        joint_names: vec!["Pitch".into()],
        positions: positions.to_vec(),
        held_link: String::new(),
    };
    Run::start(
        &goal,
        max_velocity,
        &urdf(),
        &limits(),
        &pose([0.0; 5]),
        10.0,
    )
    .unwrap()
}

#[test]
fn the_horizon_gives_the_next_points_in_order() {
    let points = run(&[1.0], 0.0).horizon(10.5);
    assert!(points.windows(2).all(|p| p[0].after_s < p[1].after_s));
    assert!(
        points
            .windows(2)
            .all(|p| p[0].pose["Pitch"] < p[1].pose["Pitch"])
    );
}

#[test]
fn only_the_joints_that_move_are_listed() {
    assert_eq!(
        run(&[1.0], 0.0).moved.into_iter().collect::<Vec<_>>(),
        ["Pitch"]
    );
}

#[test]
fn a_braked_run_ends_short_of_the_goal() {
    let mut run = run(&[1.5], 0.0);
    run.brake(11.0).unwrap();
    assert!(!run.is_over(11.0));
    assert!(run.is_over(12.0));
    assert!(run.pose(12.0)["Pitch"] < 1.5);
}
