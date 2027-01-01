// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::BTreeMap;

use nalgebra::{Isometry3, Point3, Translation3, Unit, UnitQuaternion, Vector3};
use roxmltree::{Document, Node};

use crate::Pose;

#[derive(Debug, Clone, Copy, PartialEq)]
enum Kind {
    Fixed,
    Rotating,
    Sliding,
}

struct Joint {
    name: String,
    kind: Kind,
    origin: Isometry3<f64>,
    axis: Unit<Vector3<f64>>,
}

pub struct Chain(Vec<Joint>);

pub struct End {
    pub point: Point3<f64>,
    pub speeds: BTreeMap<String, Vector3<f64>>,
}

fn child<'a, 'i>(node: Node<'a, 'i>, name: &str) -> Option<Node<'a, 'i>> {
    node.children().find(|n| n.has_tag_name(name))
}

fn triple(node: Option<Node>, attribute: &str, fallback: [f64; 3]) -> Vector3<f64> {
    let values: Option<Vec<f64>> = node
        .and_then(|n| n.attribute(attribute))
        .and_then(|text| text.split_whitespace().map(|v| v.parse().ok()).collect());
    match values.as_deref() {
        Some([x, y, z]) => Vector3::new(*x, *y, *z),
        _ => Vector3::from(fallback),
    }
}

fn joint_of(node: Node) -> Option<Joint> {
    let kind = match node.attribute("type")? {
        "fixed" => Kind::Fixed,
        "revolute" | "continuous" => Kind::Rotating,
        "prismatic" => Kind::Sliding,
        _ => return None,
    };
    if child(node, "mimic").is_some() {
        return None;
    }
    let origin = child(node, "origin");
    let xyz = triple(origin, "xyz", [0.0; 3]);
    let rpy = triple(origin, "rpy", [0.0; 3]);
    Some(Joint {
        name: node.attribute("name")?.to_owned(),
        kind,
        origin: Isometry3::from_parts(
            Translation3::from(xyz),
            UnitQuaternion::from_euler_angles(rpy.x, rpy.y, rpy.z),
        ),
        axis: Unit::new_normalize(triple(child(node, "axis"), "xyz", [1.0, 0.0, 0.0])),
    })
}

impl Chain {
    pub fn to_link(urdf: &str, link: &str) -> Option<Self> {
        let document = Document::parse(urdf).ok()?;
        let by_child: BTreeMap<&str, Node> = document
            .root_element()
            .children()
            .filter(|n| n.has_tag_name("joint"))
            .filter_map(|joint| Some((child(joint, "child")?.attribute("link")?, joint)))
            .collect();
        let mut joints = Vec::new();
        let mut next = by_child.get(link);
        while let Some(&node) = next {
            if joints.len() > by_child.len() {
                return None;
            }
            joints.push(joint_of(node)?);
            next = child(node, "parent")
                .and_then(|p| p.attribute("link"))
                .and_then(|parent| by_child.get(parent));
        }
        joints.reverse();
        (!joints.is_empty()).then_some(Self(joints))
    }

    pub fn moving(&self) -> impl Iterator<Item = &str> {
        self.0
            .iter()
            .filter(|j| j.kind != Kind::Fixed)
            .map(|j| j.name.as_str())
    }

    pub fn end(&self, pose: &Pose) -> End {
        let mut frame = Isometry3::identity();
        let mut moving = Vec::new();
        for joint in &self.0 {
            frame *= joint.origin;
            if joint.kind == Kind::Fixed {
                continue;
            }
            let at = Point3::from(frame.translation.vector);
            moving.push((joint, at, frame.rotation * joint.axis.into_inner()));
            let value = pose.get(&joint.name).copied().unwrap_or(0.0);
            frame *= match joint.kind {
                Kind::Rotating => Isometry3::from_parts(
                    Translation3::identity(),
                    UnitQuaternion::from_axis_angle(&joint.axis, value),
                ),
                _ => Isometry3::from_parts(
                    Translation3::from(joint.axis.into_inner() * value),
                    UnitQuaternion::identity(),
                ),
            };
        }
        let point = Point3::from(frame.translation.vector);
        let speeds = moving
            .into_iter()
            .map(|(joint, at, axis)| {
                let speed = match joint.kind {
                    Kind::Rotating => axis.cross(&(point - at)),
                    _ => axis,
                };
                (joint.name.clone(), speed)
            })
            .collect();
        End { point, speeds }
    }
}
