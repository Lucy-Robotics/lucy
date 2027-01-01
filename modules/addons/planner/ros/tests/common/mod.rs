// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::fs;

use lucy_planner::Pose;
use lucy_planner::limits::{Limit, Limits};

pub const JOINTS: [(&str, f64, f64); 5] = [
    ("Rotation", -1.91986, 1.91986),
    ("Pitch", -1.74533, 1.74533),
    ("Elbow", -1.81317, 1.58767),
    ("Wrist_Pitch", -1.65806, 1.65806),
    ("Wrist_Roll", -2.79253, 2.79253),
];

const TCP: &str = r#"<joint name="gripper_to_tcp" type="fixed">
  <parent link="gripper"/><child link="tcp"/>
  <origin xyz="-0.0079 -0.000218121 -0.0981274" rpy="0 3.14159 0"/>
</joint>"#;

pub fn urdf() -> String {
    let path = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../../robots/so_arm101_urdf/description/robot_description/urdf/robot_description.urdf.xacro"
    );
    let parts = fs::read_to_string(path).unwrap();
    let joints: String = parts
        .split("<joint name=")
        .skip(1)
        .filter_map(|part| part.split_once("</joint>"))
        .filter(|(joint, _)| !joint.starts_with("\"gripper_to_tcp\""))
        .map(|(joint, _)| {
            let kept: Vec<&str> = joint.lines().filter(|l| !l.contains("<limit")).collect();
            format!("<joint name={}</joint>", kept.join("\n"))
        })
        .collect();
    format!("<robot name=\"so_arm101\">{joints}{TCP}</robot>")
}

pub fn limits() -> Limits {
    JOINTS
        .iter()
        .map(|&(name, min, max)| (name.to_owned(), Limit { min, max }))
        .collect()
}

pub fn pose(values: [f64; 5]) -> Pose {
    JOINTS
        .iter()
        .zip(values)
        .map(|(joint, value)| (joint.0.to_owned(), value))
        .collect()
}
