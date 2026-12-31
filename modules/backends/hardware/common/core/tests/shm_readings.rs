use std::sync::atomic::Ordering;

use firmware_core::data::{SharedTable, ShmHeader};
use firmware_core::joint::{CommandConfig, State};
use firmware_core::robot::Robot;
use firmware_core::shm_layout::{LAYOUT_VERSION, PAYLOAD_OFFSET};

static JOINTS_CONFIG: [CommandConfig; 2] = [CommandConfig {
    default: 0.0,
    limit_min: 0.0,
    limit_max: 1.0,
}; 2];

/// Mirrored by `VoltagesSitAtSlot9` in `backends/hardware/ros2_control_hardware/test/test_shared_memory_channel.cpp`.
#[test]
fn servo_voltages_reach_shared_memory_slot_9() {
    let mut buffer = vec![0u64; ShmHeader::size_for(2).div_ceil(8)];
    let base = buffer.as_mut_ptr() as *mut u8;
    let header = unsafe { &mut *(base as *mut ShmHeader) };
    header.max_actuators = 2;
    header
        .layout_version
        .store(LAYOUT_VERSION, Ordering::Release);
    let mut shm = unsafe { SharedTable::from_raw(base, buffer.len() * 8) }.unwrap();
    let mut robot = Robot::<2, _>::new(&JOINTS_CONFIG, ());
    robot.tick(|_, state| {
        state[0] = State {
            voltage: 12.2,
            ..State::default()
        };
        state[1] = State {
            voltage: 0.0,
            ..State::default()
        };
    });

    robot.sync_read_shm(&mut shm);

    assert_eq!(shm.hw_voltages(), [12.2, 0.0]);
    let slot_9 = unsafe { base.add(PAYLOAD_OFFSET) as *const f32 }.wrapping_add(9 * 2);
    assert_eq!(shm.hw_voltages().as_ptr(), slot_9);
}
