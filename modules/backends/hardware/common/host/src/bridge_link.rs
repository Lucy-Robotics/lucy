//! Keeps a firmware bridge on the segment lucy_ros2_control_hardware publishes now.
//!
//! lucy_ros2_control_hardware (hardware.control@) creates its segment exclusively and unlinks it
//! when it stops. A bridge left mapped on the old segment never reaches the restarted
//! controller. After a crash it is worse: the bridge heartbeat makes the leftover look
//! alive to `create_segment_exclusive` (shared_memory_channel.cpp), which then refuses to
//! recreate it. So [`BridgeLink`]:
//! - leaves a segment that was unlinked or replaced, then attaches to the new one;
//! - is silent (no heartbeat, no state) until the controller bumps `command_seq`, both
//!   after attach and once `command_seq` stayed frozen for [`CONTROLLER_TIMEOUT`]. A
//!   restarted controller then finds a dead segment and recreates it. On Windows a
//!   silent segment is also closed, since a named mapping lives as long as one handle to
//!   it stays open;
//! - stores `link_state = Disconnected` when the controller goes silent, and the bridge
//!   keeps reporting it until the rearm latch clears ([`BridgeLink::rearm_pending`]), so
//!   a controller that stalled sees a lost link and requires a torque rearm;
//! - copies each command under the `command_seq` seqlock and hands over only a copy that
//!   no write overlapped.
//!
//! Rearm latch: any bump of `command_seq` hands the payload over again, and one can come
//! without a new payload. So a payload written before the outage (or found at attach)
//! must never bring torque back. From attach, silence or detach on,
//! every command goes out with torque off until one has torque off on every joint; only
//! then is a torque request honored again.

use std::time::{Duration, Instant};

use core::sync::atomic::Ordering;

use firmware_core::data::{LinkState, SharedTable};
use firmware_core::guard::Guard;
use firmware_core::joint::TorqueStatus;
use firmware_core::robot::Robot;

use crate::shm::{Shm, ShmLink};

/// lucy_ros2_control_hardware bumps `command_seq` in `write()`, each control cycle
/// (100 Hz on the SO-ARM101): it must run above 1 Hz. Well below the 2 s restart delay
/// of hardware.control@, so a restarted controller finds the segment silent.
pub const CONTROLLER_TIMEOUT: Duration = Duration::from_millis(1000);

/// Period of the attach attempts and of the check that the segment is still current.
pub const CHECK_PERIOD: Duration = Duration::from_millis(200);

/// A silent segment is held on POSIX (unlinking it needs no help, and holding it keeps
/// its inode from being reused by the next one) and closed on Windows.
const RELEASE_SILENT: bool = cfg!(windows);

/// Copies of a command are retried this often in one step when a write overlaps them;
/// past that, the next step tries again. A seq left odd by a crash never resolves: the
/// controller then counts as silent.
const READ_ATTEMPTS: usize = 3;

const COMMAND_POLL: Duration = Duration::from_micros(250);

/// Follows the controller through `command_seq`, which lucy_ros2_control_hardware bumps before
/// and after each `write()` (odd while one is in progress).
#[derive(Debug)]
pub struct CommandWatch {
    last_seq: u64,
    last_change: Instant,
    applied_seq: u64,
    writing: bool,
}

impl CommandWatch {
    /// `seq` is the `command_seq` found at attach. The watch starts silent: the
    /// controller counts as writing from the first change of `command_seq` on.
    pub fn new(seq: u64, now: Instant) -> Self {
        Self {
            last_seq: seq,
            last_change: now,
            applied_seq: seq,
            writing: false,
        }
    }

    /// Feeds the current `command_seq`.
    pub fn observe(&mut self, seq: u64, now: Instant) {
        if seq != self.last_seq {
            self.last_seq = seq;
            self.last_change = now;
            self.writing = true;
        } else if self.quiet_for(now) {
            self.writing = false;
        }
    }

    /// No change of `command_seq` since attach, or none for [`CONTROLLER_TIMEOUT`].
    pub fn silent(&self) -> bool {
        !self.writing
    }

    /// `command_seq` did not change for [`CONTROLLER_TIMEOUT`] (counted from attach
    /// when it never changed).
    fn quiet_for(&self, now: Instant) -> bool {
        now.saturating_duration_since(self.last_change) >= CONTROLLER_TIMEOUT
    }

    /// `seq` marks a complete command not handed over yet.
    pub fn is_new(&self, seq: u64) -> bool {
        self.writing && seq.is_multiple_of(2) && seq != self.applied_seq
    }

    pub fn applied(&mut self, seq: u64) {
        self.applied_seq = seq;
    }
}

/// A copy of the command arrays of a segment, `max_actuators` long.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Commands {
    pub positions: Vec<f32>,
    pub velocities: Vec<f32>,
    pub accelerations: Vec<f32>,
    pub torque_enabled: Vec<f32>,
}

impl Commands {
    fn copy_from(&mut self, table: &SharedTable) {
        let n = table.max_actuators();
        for (to, from) in [
            (&mut self.positions, table.hw_commands()),
            (&mut self.velocities, table.hw_velocities()),
            (&mut self.accelerations, table.hw_accelerations()),
            (&mut self.torque_enabled, table.hw_torque_enabled()),
        ] {
            to.clear();
            to.extend_from_slice(&from[..n]);
        }
    }

    pub fn torque(&self, joint: usize) -> TorqueStatus {
        self.torque_enabled
            .get(joint)
            .map_or(TorqueStatus::Disabled, |&t| TorqueStatus::from(t))
    }

    /// Torque off on every joint, the command that clears the rearm latch.
    pub fn torque_off(&self) -> bool {
        (0..self.torque_enabled.len()).all(|i| self.torque(i) == TorqueStatus::Disabled)
    }

    fn force_torque_off(&mut self) {
        self.torque_enabled.fill(0.0);
    }

    /// What `Robot::sync_write_shm` does, from this copy.
    pub fn write_to<const M: usize, G: Guard>(&self, robot: &mut Robot<M, G>) {
        for (i, command) in robot
            .commands_mut()
            .iter_mut()
            .enumerate()
            .take(self.positions.len())
        {
            command.position = self.positions[i];
            command.velocity = self.velocities[i];
            command.acceleration = self.accelerations[i];
            command.torque_enabled = self.torque(i);
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Event {
    Attached,
    /// The controller stopped writing: drop torque. The bridge stops beating and has
    /// stored `link_state = Disconnected`.
    Silenced,
    /// The controller writes, for the first time since attach or again after silence.
    /// Torque stays off until a torque-off command.
    Resumed,
    /// A segment the controller wrote to was left (unlinked, replaced, or silent on
    /// Windows): drop torque. A segment left before any write goes without an event.
    Detached,
}

struct Attachment {
    shm: Shm,
    watch: CommandWatch,
    /// The controller wrote since attach.
    served: bool,
}

pub struct BridgeLink {
    link: ShmLink,
    attached: Option<Attachment>,
    next_check: Instant,
    commands: Commands,
    rearm: bool,
}

impl BridgeLink {
    pub fn new(link: ShmLink, now: Instant) -> Self {
        Self {
            link,
            attached: None,
            next_check: now,
            commands: Commands::default(),
            rearm: true,
        }
    }

    pub fn name(&self) -> &str {
        self.link.name()
    }

    /// One bridge tick. `apply` gets each new complete command before the segment may be
    /// left, so the last write of a stopping controller (torque off) still goes through.
    /// While the rearm latch holds, that command has torque off on every joint.
    /// When several events happen in one tick, the last one wins: `Detached` over
    /// `Silenced`, both meaning torque off.
    pub fn step(&mut self, now: Instant, mut apply: impl FnMut(&Commands)) -> Option<Event> {
        let mut event = None;
        if let Some(at) = self.attached.as_mut() {
            let was_silent = at.watch.silent();
            at.watch.observe(command_seq(&at.shm), now);
            if at.watch.silent() != was_silent {
                if at.watch.silent() {
                    at.shm.header().set_link_state(LinkState::Disconnected);
                    self.rearm = true;
                    event = Some(Event::Silenced);
                } else {
                    at.served = true;
                    event = Some(Event::Resumed);
                }
            }
            if let Some(seq) = read_new(&at.shm, &at.watch, &mut self.commands) {
                at.watch.applied(seq);
                if self.rearm {
                    if self.commands.torque_off() {
                        self.rearm = false;
                    } else {
                        self.commands.force_torque_off();
                    }
                }
                apply(&self.commands);
            }
        }
        if now < self.next_check {
            return event;
        }
        self.next_check = now + CHECK_PERIOD;
        match self.attached.as_ref() {
            Some(at) => {
                let released = RELEASE_SILENT && at.watch.silent() && at.watch.quiet_for(now);
                if self.link.superseded(&at.shm) || released {
                    if at.served {
                        event = Some(Event::Detached);
                    }
                    self.attached = None;
                    self.rearm = true;
                }
            }
            None => {
                if let Some(shm) = self.link.try_attach() {
                    let watch = CommandWatch::new(command_seq(&shm), now);
                    self.attached = Some(Attachment {
                        shm,
                        watch,
                        served: false,
                    });
                    self.rearm = true;
                    event = Some(Event::Attached);
                }
            }
        }
        event
    }

    /// Waits until the writing controller publishes a whole new command. False at
    /// `deadline`, and at once while detached or silent: only [`BridgeLink::step`] sees
    /// a controller come back.
    pub fn wait_for_command(&self, deadline: Instant) -> bool {
        let Some(at) = self.attached.as_ref().filter(|at| !at.watch.silent()) else {
            return false;
        };
        loop {
            if at.watch.is_new(command_seq(&at.shm)) {
                return true;
            }
            if Instant::now() >= deadline {
                return false;
            }
            std::thread::sleep(COMMAND_POLL);
        }
    }

    /// The segment while its controller writes: the bridge beats and publishes states
    /// on it. `None` while detached or silent.
    pub fn serving(&mut self) -> Option<&mut Shm> {
        match self.attached.as_mut() {
            Some(at) if !at.watch.silent() => Some(&mut at.shm),
            _ => None,
        }
    }

    /// The serving block of the bridges: while the controller writes, stores
    /// `link_state` (`Connected` only with the hardware linked and the rearm latch
    /// clear) and beats, then hands the segment over for the states.
    pub fn serve(&mut self, hardware_linked: bool) -> Option<&mut Shm> {
        let connected = hardware_linked && !self.rearm;
        let shm = self.serving()?;
        shm.header().set_link_state(if connected {
            LinkState::Connected
        } else {
            LinkState::Disconnected
        });
        shm.header().beat();
        Some(shm)
    }

    /// Lets go of the segment before a wait that cannot step (board search, reflash):
    /// a held segment keeps a dead one alive on Windows. Stores
    /// `link_state = Disconnected` and sets the rearm latch; a later step attaches again.
    pub fn release(&mut self) {
        if let Some(at) = self.attached.take() {
            at.shm.header().set_link_state(LinkState::Disconnected);
        }
        self.rearm = true;
    }

    /// The rearm latch holds: torque goes out off until a torque-off command. Report
    /// `link_state = Disconnected` meanwhile, so the controller sees the link down,
    /// writes torque off (which clears the latch) and requires its own rearm. A stall
    /// that ends with `write()` would otherwise go unnoticed by it.
    pub fn rearm_pending(&self) -> bool {
        self.rearm
    }

    /// The segment, silent or not.
    pub fn attached(&mut self) -> Option<&mut Shm> {
        self.attached.as_mut().map(|at| &mut at.shm)
    }
}

fn command_seq(table: &SharedTable) -> u64 {
    table.header().command_seq.load(Ordering::Acquire)
}

/// Seqlock read: copies the command into `into` and returns its seq when it is new and
/// no write overlapped the copy.
fn read_new(table: &SharedTable, watch: &CommandWatch, into: &mut Commands) -> Option<u64> {
    for _ in 0..READ_ATTEMPTS {
        let before = command_seq(table);
        if !before.is_multiple_of(2) {
            std::hint::spin_loop();
            continue;
        }
        if !watch.is_new(before) {
            return None;
        }
        into.copy_from(table);
        // Keeps the payload reads above from moving past the re-load.
        core::sync::atomic::fence(Ordering::Acquire);
        if command_seq(table) == before {
            return Some(before);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(t0: Instant, ms: u64) -> Instant {
        t0 + Duration::from_millis(ms)
    }

    #[test]
    fn the_command_found_at_attach_waits_for_the_controller_to_write() {
        let t0 = Instant::now();
        let mut watch = CommandWatch::new(8, t0);
        watch.observe(8, at(t0, 10));
        assert!(watch.silent(), "silent until command_seq changes");
        assert!(!watch.is_new(8));
        watch.observe(9, at(t0, 20));
        assert!(!watch.silent());
        assert!(!watch.is_new(9), "write in progress");
        watch.observe(10, at(t0, 30));
        assert!(watch.is_new(10));
        watch.applied(10);
        assert!(!watch.is_new(10), "handed over once");
    }

    #[test]
    fn a_frozen_command_seq_silences_the_controller() {
        let t0 = Instant::now();
        let mut watch = CommandWatch::new(0, t0);
        watch.observe(2, at(t0, 10));
        watch.observe(2, at(t0, 1009));
        assert!(!watch.silent());
        watch.observe(2, at(t0, 1010));
        assert!(watch.silent());
        assert!(!watch.is_new(2));
    }

    #[test]
    fn a_crash_mid_write_is_never_applied() {
        let t0 = Instant::now();
        let mut watch = CommandWatch::new(4, t0);
        watch.observe(5, at(t0, 10));
        assert!(!watch.is_new(5));
        watch.observe(5, at(t0, 1010));
        assert!(watch.silent());
    }

    #[test]
    fn the_rearm_latch_needs_torque_off_on_every_joint() {
        let mut commands = Commands {
            torque_enabled: vec![0.0, f32::NAN, 0.49],
            ..Commands::default()
        };
        assert!(commands.torque_off());
        commands.torque_enabled[2] = 0.5;
        assert!(!commands.torque_off());
        commands.force_torque_off();
        assert!(commands.torque_off());
    }

    #[cfg(unix)]
    mod segments {
        use std::fs::File;
        use std::os::unix::fs::FileExt;
        use std::path::PathBuf;

        use firmware_core::data::{SHM_PAYLOAD_OFFSET, ShmHeader};

        use super::*;

        const JOINTS: usize = 2;

        /// A segment file in its own directory, and a controller-side view of it.
        struct Dir(PathBuf);

        impl Dir {
            fn new(case: &str) -> Self {
                let dir = std::env::temp_dir()
                    .join(format!("lucy_bridge_link_{}_{case}", std::process::id()));
                let _ = std::fs::remove_dir_all(&dir);
                std::fs::create_dir_all(&dir).unwrap();
                Self(dir)
            }

            fn path(&self) -> PathBuf {
                self.0.join("arm.shm")
            }

            /// What lucy_ros2_control_hardware's create does: a new file, header zeroed.
            fn create(&self) -> Controller {
                let file = File::create_new(self.path()).unwrap();
                file.set_len(ShmHeader::size_for(JOINTS) as u64).unwrap();
                let max_actuators = core::mem::offset_of!(ShmHeader, max_actuators);
                file.write_all_at(&(JOINTS as u32).to_ne_bytes(), max_actuators as u64)
                    .unwrap();
                Controller {
                    shm: ShmLink::at(self.path().to_str().unwrap())
                        .try_attach()
                        .unwrap(),
                    file,
                }
            }

            fn remove(&self) {
                std::fs::remove_file(self.path()).unwrap();
            }

            fn link(&self, now: Instant) -> BridgeLink {
                BridgeLink::new(ShmLink::at(self.path().to_str().unwrap()), now)
            }
        }

        impl Drop for Dir {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }

        /// lucy_ros2_control_hardware's view of a segment. The payload is written through the
        /// file, which shares its pages with the mappings.
        struct Controller {
            shm: Shm,
            file: File,
        }

        impl Controller {
            fn header(&self) -> &ShmHeader {
                self.shm.header()
            }
        }

        /// What one SharedMemoryChannel::Access does when it leaves the payload untouched.
        fn access(controller: &Controller) {
            controller
                .header()
                .command_seq
                .fetch_add(2, Ordering::SeqCst);
        }

        /// write(): `torque` on every joint.
        fn write(controller: &Controller, torque: f32) {
            let seq = &controller.header().command_seq;
            seq.fetch_add(1, Ordering::SeqCst);
            let bytes: Vec<u8> = [torque; JOINTS]
                .iter()
                .flat_map(|t| t.to_ne_bytes())
                .collect();
            let torque_enabled = SHM_PAYLOAD_OFFSET + 3 * JOINTS * size_of::<f32>();
            controller
                .file
                .write_all_at(&bytes, torque_enabled as u64)
                .unwrap();
            seq.fetch_add(1, Ordering::SeqCst);
        }

        fn counters(controller: &Controller) -> (u64, u64) {
            let header = controller.header();
            (
                header.heartbeat.load(Ordering::SeqCst),
                header.state_seq.load(Ordering::SeqCst),
            )
        }

        /// A step that records the commands handed to the bridge.
        fn step(link: &mut BridgeLink, now: Instant, applied: &mut Vec<Commands>) -> Option<Event> {
            link.step(now, |commands| applied.push(commands.clone()))
        }

        fn torque_on(commands: &Commands) -> bool {
            !commands.torque_off()
        }

        /// Steps every 10 ms from `from` until `until`, beating while serving.
        fn run(
            link: &mut BridgeLink,
            from: Instant,
            until: Instant,
            applied: &mut Vec<Commands>,
        ) -> Vec<Event> {
            let mut events = Vec::new();
            let mut now = from;
            while now <= until {
                events.extend(step(link, now, applied));
                if let Some(shm) = link.serving() {
                    shm.header().beat();
                    shm.header().state_seq.fetch_add(2, Ordering::SeqCst);
                }
                now += Duration::from_millis(10);
            }
            events
        }

        #[test]
        fn waiting_ends_with_a_whole_new_command_and_gives_up_at_the_deadline() {
            let dir = Dir::new("wait");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let late = || Instant::now() + Duration::from_secs(5);
            assert!(!link.wait_for_command(late()), "detached");
            step(&mut link, t0, &mut Vec::new());
            assert!(!link.wait_for_command(late()), "silent");
            assert!(t0.elapsed() < Duration::from_secs(5), "neither waits");

            write(&segment, 0.0);
            step(&mut link, at(t0, 10), &mut Vec::new());
            let deadline = Instant::now() + Duration::from_millis(2);
            assert!(!link.wait_for_command(deadline), "already handed over");
            assert!(Instant::now() >= deadline);

            segment.header().command_seq.fetch_add(1, Ordering::SeqCst);
            assert!(!link.wait_for_command(Instant::now()), "being written");
            segment.header().command_seq.fetch_add(1, Ordering::SeqCst);
            assert!(link.wait_for_command(Instant::now()));
        }

        #[test]
        fn a_recreated_segment_is_attached_again() {
            let dir = Dir::new("recreated");
            let t0 = Instant::now();
            let old = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), Some(Event::Attached));
            write(&old, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 10), &mut applied),
                Some(Event::Resumed)
            );

            // Clean stop: a last write (torque off), then unlink, seen in one tick.
            write(&old, 0.0);
            dir.remove();
            assert_eq!(
                step(&mut link, at(t0, 200), &mut applied),
                Some(Event::Detached)
            );
            assert_eq!(
                applied.len(),
                2,
                "the last write goes through before leaving"
            );
            assert!(link.attached().is_none());

            // The restarted controller already wrote once: that command waits for the
            // next bump of command_seq.
            let new = dir.create();
            write(&new, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 400), &mut applied),
                Some(Event::Attached)
            );
            assert_eq!(step(&mut link, at(t0, 410), &mut applied), None);
            assert_eq!(applied.len(), 2);
            assert!(
                link.serving().is_none(),
                "silent until the controller writes"
            );
            write(&new, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 420), &mut applied),
                Some(Event::Resumed)
            );
            assert_eq!(applied.len(), 3);

            // The bridge now beats on the new segment.
            link.serving().unwrap().header().beat();
            assert_eq!(counters(&new).0, 1);
            assert_eq!(counters(&old).0, 0);
        }

        #[test]
        fn a_segment_replaced_between_two_checks_is_left() {
            let dir = Dir::new("replaced");
            let t0 = Instant::now();
            let old = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), Some(Event::Attached));
            write(&old, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 200), &mut applied),
                Some(Event::Resumed)
            );

            dir.remove();
            let _new = dir.create();
            assert_eq!(
                step(&mut link, at(t0, 400), &mut applied),
                Some(Event::Detached)
            );
            assert_eq!(
                step(&mut link, at(t0, 600), &mut applied),
                Some(Event::Attached)
            );
        }

        #[test]
        fn a_segment_never_written_is_left_without_an_event() {
            let dir = Dir::new("unwritten");
            let t0 = Instant::now();
            let _old = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), Some(Event::Attached));
            dir.remove();
            assert_eq!(step(&mut link, at(t0, 200), &mut applied), None);
            assert!(link.attached().is_none());
        }

        #[test]
        fn a_leftover_segment_stays_still_after_attach() {
            let dir = Dir::new("leftover");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            let events = run(&mut link, t0, at(t0, 2000), &mut applied);
            assert_eq!(events, [Event::Attached]);
            assert_eq!(counters(&segment), (0, 0), "no heartbeat on a dead segment");
            assert!(applied.is_empty());
        }

        #[test]
        fn a_crashed_controller_leaves_the_segment_still() {
            let dir = Dir::new("crashed");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);
            write(&segment, 0.0);
            let mut now = at(t0, 10);
            step(&mut link, now, &mut applied);
            assert!(link.serving().is_some());
            link.serving()
                .unwrap()
                .header()
                .set_link_state(LinkState::Connected);

            // The controller stops writing: silent after CONTROLLER_TIMEOUT.
            let mut silenced = false;
            while !silenced {
                now += Duration::from_millis(10);
                assert!(now <= at(t0, 10) + CONTROLLER_TIMEOUT, "silenced in time");
                if let Some(shm) = link.serving() {
                    shm.header().beat();
                    shm.header().state_seq.fetch_add(2, Ordering::SeqCst);
                }
                silenced = step(&mut link, now, &mut applied) == Some(Event::Silenced);
            }
            assert!(
                link.serving().is_none(),
                "no heartbeat, no state while silent"
            );
            assert!(link.attached().is_some(), "held, so the next inode differs");
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);

            // create_segment_exclusive's probe now sees still counters: it may recreate.
            let before = counters(&segment);
            let events = run(
                &mut link,
                now + Duration::from_millis(10),
                now + Duration::from_millis(200),
                &mut applied,
            );
            assert!(events.is_empty());
            assert_eq!(counters(&segment), before);
            assert_eq!(applied.len(), 1);

            dir.remove();
            let _new = dir.create();
            now += Duration::from_millis(200) + CHECK_PERIOD;
            assert_eq!(step(&mut link, now, &mut applied), Some(Event::Detached));
            now += CHECK_PERIOD;
            assert_eq!(step(&mut link, now, &mut applied), Some(Event::Attached));
        }

        /// The bridges' serving block, hardware linked.
        fn serve(link: &mut BridgeLink) {
            link.serve(true);
        }

        /// A fresh segment is zeroed, torque off: the first read() bump hands that
        /// over, which clears the latch at once, and the bridge reports the link up.
        #[test]
        fn a_fresh_start_reports_connected_on_the_first_bump() {
            let dir = Dir::new("fresh");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), Some(Event::Attached));
            assert!(link.rearm_pending());
            access(&segment);
            assert_eq!(
                step(&mut link, at(t0, 10), &mut applied),
                Some(Event::Resumed)
            );
            assert_eq!(applied.len(), 1);
            assert!(!link.rearm_pending());
            serve(&mut link);
            assert_eq!(segment.header().link_state(), LinkState::Connected);
            assert_eq!(counters(&segment).0, 1);
        }

        #[test]
        fn a_released_segment_is_reported_down_and_attached_again() {
            let dir = Dir::new("released");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);
            access(&segment);
            step(&mut link, at(t0, 10), &mut applied);
            serve(&mut link);
            assert_eq!(segment.header().link_state(), LinkState::Connected);

            link.release();
            assert!(link.attached().is_none());
            assert!(link.rearm_pending());
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);
            assert_eq!(
                step(&mut link, at(t0, 200), &mut applied),
                Some(Event::Attached)
            );
            assert!(
                link.serving().is_none(),
                "silent until the controller writes"
            );
        }

        /// A controller that blocks between read() and write() ends its stall with
        /// write(), torque on: its own LinkMonitor still thinks the link healthy. The
        /// bridge reports the link down until a torque-off command, so lucy_system.cpp
        /// writes torque off, sets rearm_required and shows link_lost.
        #[test]
        fn a_stall_ended_by_write_reports_the_link_down_until_torque_off() {
            let dir = Dir::new("stall_write");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);
            write(&segment, 0.0);
            step(&mut link, at(t0, 10), &mut applied);
            serve(&mut link);
            write(&segment, 1.0);
            step(&mut link, at(t0, 20), &mut applied);
            serve(&mut link);
            assert!(torque_on(applied.last().unwrap()));
            assert_eq!(segment.header().link_state(), LinkState::Connected);

            let events = run(&mut link, at(t0, 30), at(t0, 1100), &mut applied);
            assert_eq!(events, [Event::Silenced]);
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);

            write(&segment, 1.0);
            assert_eq!(
                step(&mut link, at(t0, 1110), &mut applied),
                Some(Event::Resumed)
            );
            serve(&mut link);
            assert!(!torque_on(applied.last().unwrap()));
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);
            access(&segment);
            step(&mut link, at(t0, 1120), &mut applied);
            serve(&mut link);
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);

            // The controller sees the link down: write() sends torque off.
            write(&segment, 0.0);
            step(&mut link, at(t0, 1130), &mut applied);
            serve(&mut link);
            assert!(!link.rearm_pending());
            assert_eq!(segment.header().link_state(), LinkState::Connected);
        }

        /// An Access can bump command_seq by 2 without touching the payload.
        /// After a stall the pre-stall command (torque on) is handed over again; the
        /// latch keeps its torque off until the controller sends torque off.
        #[test]
        fn torque_stays_off_after_a_stall_until_a_torque_off_command() {
            let dir = Dir::new("stall");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);

            // Rearm after attach first: torque off, then on, is honored.
            write(&segment, 0.0);
            step(&mut link, at(t0, 10), &mut applied);
            write(&segment, 1.0);
            step(&mut link, at(t0, 20), &mut applied);
            assert!(torque_on(applied.last().unwrap()));

            // The controller stalls past the timeout.
            let events = run(&mut link, at(t0, 30), at(t0, 1100), &mut applied);
            assert_eq!(events, [Event::Silenced]);
            assert_eq!(segment.header().link_state(), LinkState::Disconnected);
            let count = applied.len();

            // It runs again: a bump only, the payload still has torque on.
            access(&segment);
            assert_eq!(
                step(&mut link, at(t0, 1110), &mut applied),
                Some(Event::Resumed)
            );
            assert_eq!(
                applied.len(),
                count + 1,
                "the old payload is handed over again"
            );
            assert!(
                !torque_on(applied.last().unwrap()),
                "with torque forced off"
            );
            for ms in [1120, 1130, 1140] {
                access(&segment);
                step(&mut link, at(t0, ms), &mut applied);
                assert!(!torque_on(applied.last().unwrap()));
            }
            write(&segment, 1.0);
            step(&mut link, at(t0, 1150), &mut applied);
            assert!(
                !torque_on(applied.last().unwrap()),
                "torque on before a torque off"
            );

            write(&segment, 0.0);
            step(&mut link, at(t0, 1160), &mut applied);
            write(&segment, 1.0);
            step(&mut link, at(t0, 1170), &mut applied);
            assert!(torque_on(applied.last().unwrap()), "rearmed");
        }

        /// The same after a re-attach: the payload found in the segment had torque on.
        #[test]
        fn torque_stays_off_after_attach_until_a_torque_off_command() {
            let dir = Dir::new("attach");
            let t0 = Instant::now();
            let segment = dir.create();
            write(&segment, 1.0);
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), Some(Event::Attached));
            access(&segment);
            assert_eq!(
                step(&mut link, at(t0, 10), &mut applied),
                Some(Event::Resumed)
            );
            assert!(!torque_on(applied.last().unwrap()));
            write(&segment, 1.0);
            step(&mut link, at(t0, 20), &mut applied);
            assert!(!torque_on(applied.last().unwrap()));
            write(&segment, 0.0);
            step(&mut link, at(t0, 30), &mut applied);
            write(&segment, 1.0);
            step(&mut link, at(t0, 40), &mut applied);
            assert!(torque_on(applied.last().unwrap()));
        }

        #[test]
        fn a_seq_left_odd_counts_as_silent() {
            let dir = Dir::new("odd");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);
            segment.header().command_seq.fetch_add(1, Ordering::SeqCst);
            let events = run(&mut link, at(t0, 10), at(t0, 1100), &mut applied);
            assert_eq!(events, [Event::Resumed, Event::Silenced]);
            assert!(applied.is_empty());
        }

        #[test]
        fn a_controller_writing_again_resumes_the_same_segment() {
            let dir = Dir::new("resumed");
            let t0 = Instant::now();
            let segment = dir.create();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            step(&mut link, t0, &mut applied);
            write(&segment, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 10), &mut applied),
                Some(Event::Resumed)
            );
            assert_eq!(
                step(&mut link, at(t0, 1010), &mut applied),
                Some(Event::Silenced)
            );
            write(&segment, 0.0);
            assert_eq!(
                step(&mut link, at(t0, 1020), &mut applied),
                Some(Event::Resumed)
            );
            assert_eq!(applied.len(), 2);
            assert!(link.serving().is_some());
        }

        #[test]
        fn no_segment_no_attach() {
            let dir = Dir::new("missing");
            let t0 = Instant::now();
            let mut link = dir.link(t0);
            let mut applied = Vec::new();
            assert_eq!(step(&mut link, t0, &mut applied), None);
            assert!(link.attached().is_none());
            let _segment = dir.create();
            assert_eq!(
                step(&mut link, at(t0, 100), &mut applied),
                None,
                "next try later"
            );
            assert_eq!(
                step(&mut link, at(t0, 200), &mut applied),
                Some(Event::Attached)
            );
        }
    }
}
