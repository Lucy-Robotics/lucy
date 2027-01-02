// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

pub mod chain;
pub mod curve;
pub mod hold;
pub mod limits;
pub mod motion;
pub mod profile;
pub mod run;

pub type Pose = std::collections::BTreeMap<String, f64>;
