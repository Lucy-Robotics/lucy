// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

mod common;

use common::{limits, pose, urdf};
use lucy_planner::motion::{Goal, path_of};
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

#[test]
fn a_move_ends_where_its_path_ends() {
    let goal = Goal {
        joint_names: vec!["Pitch".into()],
        positions: vec![0.8],
        held_link: "tcp".into(),
    };
    let from = pose([0.0, -0.3, 0.4, 0.5, 0.0]);
    let path = path_of(&goal, &urdf(), &limits(), &from).unwrap();
    let run = Run::start(&goal, 0.0, &urdf(), &limits(), &from, 0.0).unwrap();
    let end = run.pose(1000.0);
    for (name, value) in path.poses.last().unwrap() {
        assert!((end[name] - value).abs() < 1e-9, "{name}");
    }
}
