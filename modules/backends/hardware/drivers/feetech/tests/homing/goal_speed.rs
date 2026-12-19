use core::f32::consts::TAU;

use feetech::feetech::GOAL_ACCELERATION;
use firmware_core::joint::{Command, TorqueStatus};

use crate::fake_bus::FakeBus;
use crate::fixtures::driver;

fn send_goal(velocity: f32) -> FakeBus {
    let mut bus = FakeBus::with_positions(&[(1, 2048), (2, 2048)]);
    let command = Command {
        velocity,
        torque_enabled: TorqueStatus::Enabled,
        ..Command::default()
    };
    driver().set_position(&mut bus, &[command; 2]).unwrap();
    bus
}

fn sent_goal_speed(velocity: f32) -> u16 {
    send_goal(velocity).servo(1).goal_speed
}

#[test]
fn goal_speed_is_the_limit_in_steps_per_second() {
    assert_eq!(sent_goal_speed(0.0), 0);
    assert_eq!(sent_goal_speed(f32::NAN), 0);
    assert_eq!(sent_goal_speed(-1.0), 0);
    assert_eq!(sent_goal_speed(TAU), 4096);
    assert_eq!(sent_goal_speed(1e-6), 1);
    assert_eq!(sent_goal_speed(1e6), i16::MAX as u16);
}

#[test]
fn every_goal_resends_the_acceleration_a_restarted_servo_forgets() {
    let mut bus = send_goal(1.0);
    for id in [1, 2] {
        assert_eq!(bus.servo(id).acceleration, GOAL_ACCELERATION);
    }
}
