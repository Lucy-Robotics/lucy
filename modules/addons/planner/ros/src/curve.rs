// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::collections::BTreeMap;

use crate::Pose;

const SAME_POINT: f64 = 1e-12;
const SLOPE_SAMPLES: u32 = 8;

#[derive(Clone)]
pub struct Curve {
    knots: Vec<f64>,
    points: Vec<Pose>,
    slopes: Vec<Pose>,
}

fn distance(a: &Pose, b: &Pose) -> f64 {
    a.iter()
        .map(|(name, value)| (b[name] - value).powi(2))
        .sum::<f64>()
        .sqrt()
}

fn distinct(points: Vec<Pose>) -> Vec<Pose> {
    let mut kept: Vec<Pose> = Vec::with_capacity(points.len());
    for point in points {
        if kept
            .last()
            .is_none_or(|last| distance(last, &point) > SAME_POINT)
        {
            kept.push(point);
        }
    }
    kept
}

fn goes_on(a: &Pose, b: &Pose, c: &Pose, turn: f64) -> bool {
    let along: f64 = a
        .keys()
        .map(|name| (b[name] - a[name]) * (c[name] - b[name]))
        .sum();
    along >= distance(a, b) * distance(b, c) * turn.cos()
}

pub fn parts(points: Vec<Pose>, turn: f64) -> Vec<Vec<Pose>> {
    let mut parts: Vec<Vec<Pose>> = Vec::new();
    for point in distinct(points) {
        match parts.last_mut() {
            Some(part) if part.len() < 2 => part.push(point),
            Some(part) if goes_on(&part[part.len() - 2], &part[part.len() - 1], &point, turn) => {
                part.push(point)
            }
            Some(part) => {
                let corner = part[part.len() - 1].clone();
                parts.push(vec![corner, point]);
            }
            None => parts.push(vec![point]),
        }
    }
    parts
}

fn slope(before: Option<(f64, f64)>, after: Option<(f64, f64)>) -> f64 {
    match (before, after) {
        (Some((h0, d0)), Some((h1, d1))) if d0 != 0.0 && d1 != 0.0 => {
            (h1 * d0 + h0 * d1) / (h0 + h1)
        }
        (Some(_), Some(_)) => 0.0,
        (Some((_, only)), None) | (None, Some((_, only))) => only,
        (None, None) => 0.0,
    }
}

impl Curve {
    pub fn new(points: Vec<Pose>) -> Self {
        let points = distinct(points);
        let mut knots = vec![0.0];
        for pair in points.windows(2) {
            knots.push(knots[knots.len() - 1] + distance(&pair[0], &pair[1]));
        }
        let secant = |at: usize, name: &str| {
            let h = knots[at + 1] - knots[at];
            (h, (points[at + 1][name] - points[at][name]) / h)
        };
        let slopes = (0..points.len())
            .map(|at| {
                points[at]
                    .keys()
                    .map(|name| {
                        let before = (at > 0).then(|| secant(at - 1, name));
                        let after = (at + 1 < points.len()).then(|| secant(at, name));
                        (name.clone(), slope(before, after))
                    })
                    .collect()
            })
            .collect();
        Self {
            knots,
            points,
            slopes,
        }
    }

    pub fn length(&self) -> f64 {
        self.knots[self.knots.len() - 1]
    }

    pub fn at(&self, distance: f64) -> Pose {
        let next = self.knots.partition_point(|&at| at < distance);
        if next == 0 {
            return self.points[0].clone();
        }
        let next = next.min(self.points.len() - 1);
        let (from, h) = (next - 1, self.knots[next] - self.knots[next - 1]);
        let t = ((distance - self.knots[from]) / h).min(1.0);
        let (t2, t3) = (t * t, t * t * t);
        self.points[from]
            .iter()
            .map(|(name, p0)| {
                let value = (2.0 * t3 - 3.0 * t2 + 1.0) * p0
                    + (t3 - 2.0 * t2 + t) * h * self.slopes[from][name]
                    + (3.0 * t2 - 2.0 * t3) * self.points[next][name]
                    + (t3 - t2) * h * self.slopes[next][name];
                (name.clone(), value)
            })
            .collect()
    }

    fn segments(&self, name: &str) -> impl Iterator<Item = (f64, f64, f64, f64)> {
        (1..self.points.len()).map(move |next| {
            let h = self.knots[next] - self.knots[next - 1];
            let secant = (self.points[next][name] - self.points[next - 1][name]) / h;
            (
                h,
                secant,
                self.slopes[next - 1][name],
                self.slopes[next][name],
            )
        })
    }

    pub fn steepest(&self) -> BTreeMap<String, f64> {
        self.points[0]
            .keys()
            .map(|name| {
                let steepest = self
                    .segments(name)
                    .flat_map(|(_, secant, m0, m1)| {
                        (0..=SLOPE_SAMPLES).map(move |i| {
                            let t = f64::from(i) / f64::from(SLOPE_SAMPLES);
                            ((6.0 * t - 6.0 * t * t) * secant
                                + (3.0 * t * t - 4.0 * t + 1.0) * m0
                                + (3.0 * t * t - 2.0 * t) * m1)
                                .abs()
                        })
                    })
                    .fold(0.0, f64::max);
                (name.clone(), steepest)
            })
            .collect()
    }

    pub fn sharpest(&self) -> f64 {
        self.points[0]
            .keys()
            .flat_map(|name| self.segments(name))
            .map(|(h, secant, m0, m1)| {
                let start = (6.0 * secant - 4.0 * m0 - 2.0 * m1) / h;
                let end = (2.0 * m0 + 4.0 * m1 - 6.0 * secant) / h;
                start.abs().max(end.abs())
            })
            .fold(0.0, f64::max)
    }
}
