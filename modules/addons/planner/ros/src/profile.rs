// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use rsruckig::prelude::*;

use crate::Pose;
use crate::curve::{Curve, parts};
use crate::limits::Speeds;
use crate::motion::Path;

const MAX_ACCELERATION: f64 = 4.0;
const MAX_JERK: f64 = 40.0;
const STRAIGHT_TURN_RAD: f64 = 1e-4;
const CORNER_TURN_RAD: f64 = 0.17;

struct Leg {
    curve: Curve,
    trajectory: Trajectory<1>,
}

pub struct Profile {
    legs: Vec<Leg>,
    before: f64,
    length: f64,
}

struct At<'a> {
    leg: &'a Leg,
    time: f64,
    before: f64,
}

fn calculate(input: &InputParameter<1>) -> Result<Trajectory<1>, RuckigError> {
    let mut trajectory = Trajectory::new(None);
    Ruckig::<1, ThrowErrorHandler>::new(None, 0.01).calculate(input, &mut trajectory)?;
    Ok(trajectory)
}

fn steepest(curve: &Curve) -> f64 {
    let steepest = curve.steepest().into_values().fold(0.0, f64::max);
    if steepest > 0.0 { steepest } else { 1.0 }
}

impl Leg {
    fn new(curve: Curve, max_velocity: f64, speeds: &Speeds) -> Result<Self, RuckigError> {
        let bend = curve.sharpest();
        let mut velocity = curve
            .steepest()
            .iter()
            .filter(|(_, slope)| **slope > 0.0)
            .map(|(name, slope)| {
                let limit = speeds.get(name).copied().unwrap_or(f64::INFINITY);
                limit.min(max_velocity) / slope
            })
            .reduce(f64::min)
            .unwrap_or(max_velocity);
        if bend > 0.0 {
            velocity = velocity.min((MAX_ACCELERATION / bend).sqrt());
        }
        let mut input = InputParameter::new(None);
        input.target_position[0] = curve.length();
        input.max_velocity[0] = velocity;
        input.max_acceleration[0] = MAX_ACCELERATION / steepest(&curve);
        input.max_jerk[0] = MAX_JERK / steepest(&curve);
        let trajectory = calculate(&input)?;
        Ok(Self { curve, trajectory })
    }

    fn travelled(&self, time: f64) -> f64 {
        let time = time.clamp(0.0, self.trajectory.get_duration());
        self.trajectory.state_at(time).position[0].clamp(0.0, self.curve.length())
    }
}

impl Profile {
    pub fn new(path: &Path, max_velocity: f64, speeds: &Speeds) -> Result<Self, RuckigError> {
        let turn = match path.curved {
            true => CORNER_TURN_RAD,
            false => STRAIGHT_TURN_RAD,
        };
        let legs = parts(path.poses.clone(), turn)
            .into_iter()
            .map(|part| Leg::new(Curve::new(part), max_velocity, speeds))
            .collect::<Result<Vec<_>, _>>()?;
        let length = legs.iter().map(|leg| leg.curve.length()).sum();
        Ok(Self {
            legs,
            before: 0.0,
            length,
        })
    }

    pub fn duration(&self) -> f64 {
        self.legs
            .iter()
            .map(|leg| leg.trajectory.get_duration())
            .sum()
    }

    fn at(&self, time: f64) -> At<'_> {
        let mut at = At {
            leg: &self.legs[0],
            time,
            before: self.before,
        };
        for leg in &self.legs[1..] {
            let duration = at.leg.trajectory.get_duration();
            if at.time <= duration {
                break;
            }
            at = At {
                time: at.time - duration,
                before: at.before + at.leg.curve.length(),
                leg,
            };
        }
        at
    }

    pub fn progress(&self, time: f64) -> f64 {
        let at = self.at(time);
        match self.length > 0.0 {
            true => (at.before + at.leg.travelled(at.time)) / self.length,
            false => 1.0,
        }
    }

    pub fn pose(&self, time: f64) -> Pose {
        let at = self.at(time);
        at.leg.curve.at(at.leg.travelled(at.time))
    }

    pub fn braked(&self, time: f64) -> Result<Self, RuckigError> {
        let at = self.at(time);
        let time = at.time.clamp(0.0, at.leg.trajectory.get_duration());
        let state = at.leg.trajectory.state_at(time);
        let mut input = InputParameter::new(None);
        input.control_interface = ControlInterface::Velocity;
        input.current_position[0] = state.position[0];
        input.current_velocity[0] = state.velocity[0];
        input.current_acceleration[0] = state.acceleration[0];
        input.max_acceleration[0] = MAX_ACCELERATION / steepest(&at.leg.curve);
        input.max_jerk[0] = MAX_JERK / steepest(&at.leg.curve);
        Ok(Self {
            legs: vec![Leg {
                curve: at.leg.curve.clone(),
                trajectory: calculate(&input)?,
            }],
            before: at.before,
            length: self.length,
        })
    }
}
