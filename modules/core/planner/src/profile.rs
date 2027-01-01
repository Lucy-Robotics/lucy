// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use rsruckig::prelude::*;

use crate::Pose;

const MAX_ACCELERATION: f64 = 4.0;
const MAX_JERK: f64 = 40.0;

pub struct Profile {
    path: Vec<Pose>,
    lengths: Vec<f64>,
    trajectory: Trajectory<1>,
}

fn distance(a: &Pose, b: &Pose) -> f64 {
    a.iter()
        .map(|(name, value)| (b[name] - value).abs())
        .fold(0.0, f64::max)
}

fn calculate(input: &InputParameter<1>) -> Result<Trajectory<1>, RuckigError> {
    let mut trajectory = Trajectory::new(None);
    Ruckig::<1, ThrowErrorHandler>::new(None, 0.01).calculate(input, &mut trajectory)?;
    Ok(trajectory)
}

impl Profile {
    pub fn new(path: Vec<Pose>, max_velocity: f64) -> Result<Self, RuckigError> {
        let mut lengths = vec![0.0];
        for pair in path.windows(2) {
            lengths.push(lengths[lengths.len() - 1] + distance(&pair[0], &pair[1]));
        }
        let mut input = InputParameter::new(None);
        input.target_position[0] = lengths[lengths.len() - 1];
        input.max_velocity[0] = max_velocity;
        input.max_acceleration[0] = MAX_ACCELERATION;
        input.max_jerk[0] = MAX_JERK;
        let trajectory = calculate(&input)?;
        Ok(Self {
            path,
            lengths,
            trajectory,
        })
    }

    pub fn duration(&self) -> f64 {
        self.trajectory.get_duration()
    }

    fn length(&self) -> f64 {
        self.lengths[self.lengths.len() - 1]
    }

    fn travelled(&self, time: f64) -> f64 {
        self.trajectory.state_at(time.min(self.duration())).position[0].clamp(0.0, self.length())
    }

    pub fn progress(&self, time: f64) -> f64 {
        match self.length() > 0.0 {
            true => self.travelled(time) / self.length(),
            false => 1.0,
        }
    }

    pub fn pose(&self, time: f64) -> Pose {
        let travelled = self.travelled(time);
        let next = self.lengths.partition_point(|&at| at < travelled);
        if next == 0 {
            return self.path[0].clone();
        }
        let (from, to) = (&self.path[next - 1], &self.path[next]);
        let part =
            (travelled - self.lengths[next - 1]) / (self.lengths[next] - self.lengths[next - 1]);
        from.iter()
            .map(|(name, value)| (name.clone(), value + part * (to[name] - value)))
            .collect()
    }

    pub fn braked(&self, time: f64) -> Result<Self, RuckigError> {
        let state = self.trajectory.state_at(time.min(self.duration()));
        let mut input = InputParameter::new(None);
        input.control_interface = ControlInterface::Velocity;
        input.current_position[0] = state.position[0];
        input.current_velocity[0] = state.velocity[0];
        input.current_acceleration[0] = state.acceleration[0];
        input.max_acceleration[0] = MAX_ACCELERATION;
        input.max_jerk[0] = MAX_JERK;
        Ok(Self {
            path: self.path.clone(),
            lengths: self.lengths.clone(),
            trajectory: calculate(&input)?,
        })
    }
}
