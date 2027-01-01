// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

mod common;

use common::{JOINTS, limits, pose, urdf};
use lucy_planner::Pose;
use lucy_planner::chain::Chain;
use lucy_planner::hold::{MAX_STEP_RAD, hold_point};

fn arm() -> Chain {
    Chain::to_link(&urdf(), "tcp").unwrap()
}

#[test]
fn the_tool_stays_within_1_mm_along_every_path_in_small_steps_within_the_limits() {
    let (chain, limits) = (arm(), limits());
    let mut seed: u64 = 1;
    let mut random = move || {
        seed = seed * 16807 % 2147483647;
        seed as f64 / 2147483647.0
    };
    let mut moved = 0;
    for _ in 0..40 {
        let from = pose(JOINTS.map(|(_, min, max)| (min + random() * (max - min)) * 0.6));
        let point = chain.end(&from).point;
        for (name, min, max) in JOINTS {
            for value in [min, max] {
                let mut previous = from.clone();
                for next in hold_point(&chain, point, &limits, &from, name, value).path {
                    moved += 1;
                    for t in [0.25, 0.5, 0.75, 1.0] {
                        let between: Pose = previous
                            .iter()
                            .map(|(j, v)| (j.clone(), v + t * (next[j] - v)))
                            .collect();
                        assert!((chain.end(&between).point - point).norm() < 1e-3);
                    }
                    for (joint, limit) in &limits {
                        assert!((next[joint] - previous[joint]).abs() <= MAX_STEP_RAD + 1e-6);
                        assert!(next[joint] >= limit.min && next[joint] <= limit.max);
                    }
                    previous = next;
                }
            }
        }
    }
    assert!(moved > 1000, "{moved} steps");
}

#[test]
fn a_joint_reaches_the_value_asked_for_when_the_others_can_make_up_for_it() {
    let (chain, limits) = (arm(), limits());
    let from = pose([0.2, -0.3, 0.4, 0.5, 0.1]);
    let point = chain.end(&from).point;
    for (name, value) in [
        ("Pitch", -0.2),
        ("Elbow", 0.6),
        ("Wrist_Pitch", 0.3),
        ("Wrist_Roll", 1.5),
    ] {
        let held = hold_point(&chain, point, &limits, &from, name, value);
        assert!(held.reached, "{name}");
        assert_eq!(held.path.last().unwrap()[name], value);
    }
}

#[test]
fn the_base_stops_at_once_as_no_other_joint_can_make_up_for_it() {
    let (chain, limits) = (arm(), limits());
    let from = pose([0.0, -0.3, 0.4, 0.5, 0.0]);
    let held = hold_point(
        &chain,
        chain.end(&from).point,
        &limits,
        &from,
        "Rotation",
        1.0,
    );
    assert!(!held.reached);
    assert!(held.path.last().is_none_or(|p| p["Rotation"].abs() < 0.1));
}

#[test]
fn a_joint_without_limits_stays_still() {
    let chain = arm();
    let mut limits = limits();
    limits.remove("Wrist_Pitch");
    let from = pose([0.0, -0.3, 0.4, 0.5, 0.3]);
    let held = hold_point(
        &chain,
        chain.end(&from).point,
        &limits,
        &from,
        "Wrist_Roll",
        0.4,
    );
    assert!(held.path.iter().all(|p| p["Wrist_Pitch"] == 0.5));
}

#[test]
fn there_is_no_chain_to_a_missing_link_nor_through_a_mimic_joint() {
    let robot = |inside: &str| {
        format!(
            "<robot><joint name=\"j\" type=\"revolute\"><parent link=\"a\"/><child link=\"b\"/>{inside}</joint></robot>"
        )
    };
    assert!(Chain::to_link(&robot(""), "tcp").is_none());
    assert!(Chain::to_link(&robot("<mimic joint=\"k\"/>"), "b").is_none());
    assert!(Chain::to_link(&robot(""), "b").is_some());
}

#[test]
fn a_sliding_joint_moves_the_end_along_its_axis() {
    let slide = Chain::to_link(
        "<robot><joint name=\"j\" type=\"prismatic\"><parent link=\"a\"/><child link=\"b\"/><origin xyz=\"1 0 0\"/><axis xyz=\"0 0 1\"/></joint></robot>",
        "b",
    )
    .unwrap();
    let end = slide.end(&[("j".to_owned(), 0.5)].into());
    assert_eq!(end.point.coords.as_slice(), [1.0, 0.0, 0.5]);
    assert_eq!(end.speeds["j"].as_slice(), [0.0, 0.0, 1.0]);
}
