use core::fmt;
use core::sync::atomic::Ordering;

use portable_atomic::{AtomicU32, AtomicU64};

use crate::shm_layout::{self, Element, LAYOUT_VERSION, column};

#[repr(C)]
pub struct ShmHeader {
    pub command_seq: AtomicU64,
    pub layout_version: AtomicU32,
    _pad0: [u8; 52],
    pub state_seq: AtomicU64,
    _pad1: [u8; 56],
    pub heartbeat: AtomicU64,
    pub max_actuators: u32,
    pub link_state: AtomicU32,
}

const _: () = assert!(size_of::<ShmHeader>() == shm_layout::PAYLOAD_OFFSET);
const _: () =
    assert!(core::mem::offset_of!(ShmHeader, command_seq) == shm_layout::COMMAND_SEQ_OFFSET);
const _: () =
    assert!(core::mem::offset_of!(ShmHeader, layout_version) == shm_layout::LAYOUT_VERSION_OFFSET);
const _: () = assert!(core::mem::offset_of!(ShmHeader, state_seq) == shm_layout::STATE_SEQ_OFFSET);
const _: () = assert!(core::mem::offset_of!(ShmHeader, heartbeat) == shm_layout::HEARTBEAT_OFFSET);
const _: () =
    assert!(core::mem::offset_of!(ShmHeader, max_actuators) == shm_layout::MAX_ACTUATORS_OFFSET);
const _: () =
    assert!(core::mem::offset_of!(ShmHeader, link_state) == shm_layout::LINK_STATE_OFFSET);

#[repr(u32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LinkState {
    Disconnected = 0,
    Connected = 1,
}

impl ShmHeader {
    pub const fn size_for(max_actuators: usize) -> usize {
        shm_layout::PAYLOAD_OFFSET.div_ceil(64) * 64
            + shm_layout::COLUMNS * max_actuators * size_of::<Element>()
    }

    pub fn beat(&self) {
        self.heartbeat.fetch_add(1, Ordering::Release);
    }

    pub fn set_link_state(&self, state: LinkState) {
        self.link_state.store(state as u32, Ordering::Release);
    }

    pub fn link_state(&self) -> LinkState {
        match self.link_state.load(Ordering::Acquire) {
            1 => LinkState::Connected,
            _ => LinkState::Disconnected,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AttachError {
    TooSmall,
    NoLayoutVersion,
    OtherLayout { found: u32 },
}

impl fmt::Display for AttachError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::TooSmall => write!(f, "smaller than its layout"),
            Self::NoLayoutVersion => write!(
                f,
                "no layout version yet: the controller is starting, or lucy_ros2_control_hardware is older than this bridge and must be rebuilt"
            ),
            Self::OtherLayout { found } => write!(
                f,
                "layout {found:#010x}, this bridge expects {LAYOUT_VERSION:#010x}: rebuild lucy_ros2_control_hardware and the bridge together"
            ),
        }
    }
}

pub struct SharedTable {
    base: *mut u8,
    len: usize,
}

impl SharedTable {
    /// # Safety
    ///
    /// `base` must stay valid and exclusively ours for `len` bytes.
    pub unsafe fn from_raw(base: *mut u8, len: usize) -> Result<Self, AttachError> {
        if len < size_of::<ShmHeader>() {
            return Err(AttachError::TooSmall);
        }
        let table = Self { base, len };
        match table.header().layout_version.load(Ordering::Acquire) {
            LAYOUT_VERSION => {}
            0 => return Err(AttachError::NoLayoutVersion),
            found => return Err(AttachError::OtherLayout { found }),
        }
        if len < ShmHeader::size_for(table.header().max_actuators as usize) {
            return Err(AttachError::TooSmall);
        }
        Ok(table)
    }

    pub fn header(&self) -> &ShmHeader {
        unsafe { &*(self.base as *const ShmHeader) }
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    pub fn max_actuators(&self) -> usize {
        self.header().max_actuators as usize
    }

    fn array(&self, idx: usize) -> *mut f32 {
        unsafe {
            (self.base.add(shm_layout::PAYLOAD_OFFSET) as *mut Element)
                .add(idx * self.max_actuators())
        }
    }

    fn slice(&self, idx: usize) -> &[f32] {
        unsafe { core::slice::from_raw_parts(self.array(idx), self.max_actuators()) }
    }

    fn slice_mut(&mut self, idx: usize) -> &mut [f32] {
        unsafe { core::slice::from_raw_parts_mut(self.array(idx), self.max_actuators()) }
    }

    pub fn hw_commands(&self) -> &[f32] {
        self.slice(column::COMMANDS)
    }
    pub fn hw_velocities(&self) -> &[f32] {
        self.slice(column::VELOCITIES)
    }
    pub fn hw_accelerations(&self) -> &[f32] {
        self.slice(column::ACCELERATIONS)
    }
    pub fn hw_torque_enabled(&self) -> &[f32] {
        self.slice(column::TORQUE_ENABLED)
    }

    pub fn hw_positions(&self) -> &[f32] {
        self.slice(column::POSITIONS)
    }
    pub fn hw_positions_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::POSITIONS)
    }
    pub fn hw_temperatures(&self) -> &[f32] {
        self.slice(column::TEMPERATURES)
    }
    pub fn hw_temperatures_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::TEMPERATURES)
    }
    pub fn hw_efforts(&self) -> &[f32] {
        self.slice(column::EFFORTS)
    }
    pub fn hw_efforts_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::EFFORTS)
    }
    pub fn hw_currents(&self) -> &[f32] {
        self.slice(column::CURRENTS)
    }
    pub fn hw_currents_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::CURRENTS)
    }
    pub fn hw_loads(&self) -> &[f32] {
        self.slice(column::LOADS)
    }
    pub fn hw_loads_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::LOADS)
    }
    pub fn hw_voltages(&self) -> &[f32] {
        self.slice(column::VOLTAGES)
    }
    pub fn hw_voltages_mut(&mut self) -> &mut [f32] {
        self.slice_mut(column::VOLTAGES)
    }
}
