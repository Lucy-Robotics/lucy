use core::f32::consts::{PI, TAU};

use firmware_core::joint::{Command, TorqueStatus};

use crate::fake_bus::FakeBus;
use crate::fixtures::driver;

fn sent_goal(position: f32) -> u16 {
    let mut bus = FakeBus::with_positions(&[(1, 2048), (2, 2048)]);
    let command = Command {
        position,
        torque_enabled: TorqueStatus::Enabled,
        ..Command::default()
    };
    driver().set_position(&mut bus, &[command; 2]).unwrap();
    bus.servo(1).goal_position
}

#[test]
fn a_full_turn_goal_stays_on_the_last_tick_of_the_servo() {
    assert_eq!(sent_goal(0.0), 0);
    assert_eq!(sent_goal(PI), 2048);
    assert_eq!(sent_goal(TAU), 4095);
}
