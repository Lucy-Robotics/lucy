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

const SAMPLE_S: f64 = 0.005;

fn speeds(run: &Run, joint: &str) -> Vec<f64> {
    (0..5000)
        .map(|i| f64::from(i) * SAMPLE_S)
        .map(|t| (run.pose(t + SAMPLE_S)[joint] - run.pose(t)[joint]) / SAMPLE_S)
        .collect()
}

fn largest_jump(speeds: &[f64]) -> f64 {
    speeds
        .windows(2)
        .map(|pair| (pair[1] - pair[0]).abs())
        .fold(0.0, f64::max)
}

fn goal(joint: &str, positions: &[f64], held_link: &str) -> Goal {
    Goal {
        joint_names: vec![joint.into()],
        positions: positions.to_vec(),
        held_link: held_link.into(),
    }
}

#[test]
fn a_held_link_is_refused_when_a_joint_that_moves_it_has_no_controller() {
    let mut from = pose([0.0, -0.3, 0.4, 0.5, 0.0]);
    from.remove("Wrist_Pitch");
    let goal = goal("Pitch", &[0.0], "tcp");
    let refused = Run::start(&goal, 0.0, &urdf(), &limits(), &from, 0.0);
    assert!(refused.is_err());
}

#[test]
fn no_joint_goes_faster_than_the_robot_declares() {
    let mut robot = urdf();
    let joint = robot.find("<joint name=\"Pitch\"").unwrap();
    let inside = joint + robot[joint..].find('>').unwrap() + 1;
    robot.insert_str(
        inside,
        "<limit lower=\"-1.7\" upper=\"1.7\" velocity=\"0.2\"/>",
    );
    let goal = goal("Pitch", &[1.0], "");
    let run = Run::start(&goal, 2.0, &robot, &limits(), &pose([0.0; 5]), 0.0).unwrap();
    assert!(speeds(&run, "Pitch").iter().all(|v| v.abs() <= 0.2 + 1e-6));
    assert!((run.pose(1000.0)["Pitch"] - 1.0).abs() < 1e-9);
}

#[test]
fn a_joint_that_turns_back_does_not_jump_in_speed() {
    let speeds = speeds(&run(&[1.0, 0.0], 0.0), "Pitch");
    assert!(
        largest_jump(&speeds) <= 8.0 * SAMPLE_S,
        "{}",
        largest_jump(&speeds)
    );
}

#[test]
fn stopping_gives_the_whole_brake_down_to_rest() {
    let mut run = run(&[1.5], 0.0);
    let points = run.stop(11.0).unwrap();
    let end = &points[points.len() - 1];
    assert!((end.pose["Pitch"] - run.pose(1000.0)["Pitch"]).abs() < 1e-9);
}

#[test]
fn a_held_move_keeps_every_joint_within_the_acceleration_limit() {
    let from = pose([0.0, -0.3, 0.4, 0.5, 0.0]);
    for value in [-1.2, 0.0, 0.8] {
        let run = Run::start(
            &goal("Pitch", &[value], "tcp"),
            0.0,
            &urdf(),
            &limits(),
            &from,
            0.0,
        )
        .unwrap();
        for joint in from.keys() {
            let jump = largest_jump(&speeds(&run, joint));
            assert!(jump <= 6.0 * SAMPLE_S, "{joint} to {value}: {jump}");
        }
    }
}
