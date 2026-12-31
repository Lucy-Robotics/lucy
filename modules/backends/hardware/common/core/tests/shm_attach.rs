use std::sync::atomic::Ordering;

use firmware_core::data::{AttachError, SharedTable, ShmHeader};
use firmware_core::shm_layout::{self, LAYOUT_VERSION, column};

const JOINTS: usize = 2;

fn attach(version: u32) -> Option<AttachError> {
    let mut buffer = vec![0u64; ShmHeader::size_for(JOINTS).div_ceil(8)];
    let base = buffer.as_mut_ptr() as *mut u8;
    let header = unsafe { &mut *(base as *mut ShmHeader) };
    header.max_actuators = JOINTS as u32;
    header.layout_version.store(version, Ordering::Release);
    unsafe { SharedTable::from_raw(base, buffer.len() * 8) }.err()
}

#[test]
fn a_segment_of_the_same_layout_is_attached() {
    assert_eq!(attach(LAYOUT_VERSION), None);
}

#[test]
fn a_segment_without_version_is_refused() {
    assert_eq!(attach(0), Some(AttachError::NoLayoutVersion));
}

#[test]
fn a_segment_of_another_layout_is_refused_with_both_versions() {
    let found = LAYOUT_VERSION ^ 1;
    let error = attach(found).unwrap();
    assert_eq!(error, AttachError::OtherLayout { found });
    let message = error.to_string();
    assert!(message.contains(&format!("{found:#010x}")));
    assert!(message.contains(&format!("{LAYOUT_VERSION:#010x}")));
}

#[test]
fn the_layout_keeps_its_offsets_and_columns() {
    assert_eq!(shm_layout::COMMAND_SEQ_OFFSET, 0);
    assert_eq!(shm_layout::LAYOUT_VERSION_OFFSET, 8);
    assert_eq!(shm_layout::STATE_SEQ_OFFSET, 64);
    assert_eq!(shm_layout::HEARTBEAT_OFFSET, 128);
    assert_eq!(shm_layout::MAX_ACTUATORS_OFFSET, 136);
    assert_eq!(shm_layout::LINK_STATE_OFFSET, 140);
    assert_eq!(shm_layout::PAYLOAD_OFFSET, 144);
    assert_eq!(column::COMMANDS, 0);
    assert_eq!(column::TORQUE_ENABLED, 3);
    assert_eq!(column::POSITIONS, 4);
    assert_eq!(column::VOLTAGES, 9);
}
