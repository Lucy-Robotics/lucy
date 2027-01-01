// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Limit {
    pub min: f64,
    pub max: f64,
}

pub type Limits = BTreeMap<String, Limit>;

pub fn limits_of(urdf: &str) -> Result<Limits, roxmltree::Error> {
    let document = roxmltree::Document::parse(urdf)?;
    let joints = document
        .root_element()
        .children()
        .filter(|n| n.has_tag_name("joint"));
    Ok(joints
        .filter_map(|joint| {
            let limit = joint.children().find(|n| n.has_tag_name("limit"))?;
            let bound = |name| limit.attribute(name)?.parse().ok();
            let limit = Limit {
                min: bound("lower")?,
                max: bound("upper")?,
            };
            Some((joint.attribute("name")?.to_owned(), limit))
        })
        .collect())
}
