use std::io::Write;
use std::time::{Duration, Instant};

use firmware_core::data::LinkState;
use host::shm::{Shm, ShmLink, node_name};
use host::signal::{install_stop_handler, stop_requested};
use telemetry::loop_timer::{LoopTimer, Pace};

mod resources;

mod maintenance;

mod board;
use board::init;

mod command_wait;
use command_wait::wait_for_command;

mod config;
mod maintenance_handler;
mod status_report;
#[cfg(test)]
mod test_support;
mod usb_port;
use config::{
    TIMING_WINDOW_TICKS, Telemetry, get_robot, robot_release, robot_tick, set_position_gains,
    tick_period_us,
};
use maintenance_handler::handle_maintenance;

const ADAPTER_REFRESH_TICKS: u64 = 100;
const SHM_RETRY_TICKS: u64 = 20;
/// Past the period, so a command slightly late is still awaited instead of skipped.
const COMMAND_GRACE: Duration = Duration::from_millis(5);
const COMMAND_POLL: Duration = Duration::from_micros(250);

fn main() {
    let node = node_name();
    let mut shm_link = ShmLink::new(&node);
    let mut ass: Option<Shm> = None;

    let mut robot = get_robot();
    let mut board = init();
    let rate_hz = std::env::var("LUCY_CONTROL_RATE_HZ").ok();
    let mut telemetry = Telemetry {
        loop_timer: LoopTimer::new(tick_period_us(rate_hz.as_deref()), TIMING_WINDOW_TICKS),
        ..Telemetry::default()
    };

    // Control must keep working without it: only calibration needs this socket.
    let socket = maintenance::socket_path(&node);
    let mut maintenance_server = match maintenance::Server::bind(&socket) {
        Ok(server) => Some(server),
        Err(e) => {
            let _ = writeln!(
                std::io::stderr(),
                "Warning: no maintenance socket at {}: {e}",
                socket.display()
            );
            None
        }
    };

    install_stop_handler();

    let mut last_command_seq = 0;

    let epoch = Instant::now();
    let now_us = || epoch.elapsed().as_micros() as u32;
    let mut tick_count: u64 = 0;
    let mut faulted = false;
    let mut gains_set = false;

    while !stop_requested() {
        if let Some(report) = telemetry.loop_timer.begin(now_us()) {
            let _ = writeln!(std::io::stdout(), "Loop timing: {report}");
        }

        if ass.is_none()
            && tick_count.is_multiple_of(SHM_RETRY_TICKS)
            && let Some(attached) = shm_link.try_attach()
        {
            last_command_seq = command_seq(&attached);
            ass = Some(attached);
        }

        if let Some(ass) = ass.as_ref() {
            let command_seq = command_seq(ass);
            if command_seq.is_multiple_of(2) && command_seq != last_command_seq {
                robot.sync_write_shm(ass);
                last_command_seq = command_seq;
            }
        }

        if !board.connected() && tick_count.is_multiple_of(ADAPTER_REFRESH_TICKS) {
            board.refresh();
        }

        robot_tick(tick_count, &mut robot, &mut board, &mut telemetry);

        if !board.connected() {
            gains_set = false;
        } else if !gains_set && tick_count.is_multiple_of(ADAPTER_REFRESH_TICKS) {
            gains_set = set_position_gains(&mut board);
        }

        if let Some(ass) = ass.as_mut() {
            ass.header().set_link_state(if board.connected() {
                LinkState::Connected
            } else {
                LinkState::Disconnected
            });
            ass.header().beat();
            ass.header()
                .state_seq
                .fetch_add(1, core::sync::atomic::Ordering::SeqCst);
            if telemetry.has_read_a_servo() {
                robot.sync_read_shm(ass);
            }
            ass.header()
                .state_seq
                .fetch_add(1, core::sync::atomic::Ordering::SeqCst);
        }

        if robot.faulted() != faulted {
            faulted = robot.faulted();
            let _ = writeln!(
                std::io::stderr(),
                "Warning: protection {}",
                if faulted {
                    "tripped, torque held off"
                } else {
                    "released"
                }
            );
        }

        if let Some(server) = maintenance_server.as_mut() {
            server.poll(|request| handle_maintenance(request, &robot, &mut board, &telemetry));
        }

        if stop_requested() {
            break;
        }

        match telemetry.loop_timer.end(now_us()) {
            Pace::Wait(us) => {
                let remaining = Duration::from_micros(us.into());
                match ass.as_ref() {
                    Some(ass) => {
                        let give_up = Instant::now() + remaining + COMMAND_GRACE;
                        let pause = || {
                            std::thread::sleep(COMMAND_POLL);
                            Instant::now() < give_up
                        };
                        if wait_for_command(last_command_seq, || command_seq(ass), pause) {
                            telemetry.loop_timer.resync(now_us());
                        }
                    }
                    None => std::thread::sleep(remaining),
                }
            }
            Pace::Late(us) => {
                let _ = writeln!(
                    std::io::stderr(),
                    "Warning: tick took longer than expected {:?}",
                    Duration::from_micros(us.into())
                );
            }
        }
        tick_count += 1;
    }

    robot_release(&mut board);
    if let Some(ass) = ass {
        ass.header().set_link_state(LinkState::Disconnected);
    }
}

fn command_seq(ass: &Shm) -> u64 {
    ass.header()
        .command_seq
        .load(core::sync::atomic::Ordering::SeqCst)
}
