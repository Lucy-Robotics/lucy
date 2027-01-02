// GENERATED from common/shm_layout.toml, DO NOT EDIT. Run: python modules/backends/hardware/scripts/generate_shm_layout.py

pub type Element = f32;

pub const LAYOUT_VERSION: u32 = 0xa22a5699;
pub const COMMAND_SEQ_OFFSET: usize = 0;
pub const LAYOUT_VERSION_OFFSET: usize = 8;
pub const STATE_SEQ_OFFSET: usize = 64;
pub const HEARTBEAT_OFFSET: usize = 128;
pub const MAX_ACTUATORS_OFFSET: usize = 136;
pub const LINK_STATE_OFFSET: usize = 140;
pub const PAYLOAD_OFFSET: usize = 144;
pub const COLUMNS: usize = 10;

pub mod column {
    pub const COMMANDS: usize = 0;
    pub const VELOCITIES: usize = 1;
    pub const ACCELERATIONS: usize = 2;
    pub const TORQUE_ENABLED: usize = 3;
    pub const POSITIONS: usize = 4;
    pub const TEMPERATURES: usize = 5;
    pub const EFFORTS: usize = 6;
    pub const CURRENTS: usize = 7;
    pub const LOADS: usize = 8;
    pub const VOLTAGES: usize = 9;
}
