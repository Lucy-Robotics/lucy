use std::io::Write;
use std::time::{Duration, Instant};

use host::bridge_link::{BridgeLink, Event};
use host::shm::{ShmLink, node_name};
use host::signal::{install_stop_handler, stop_requested};
use telemetry::loop_timer::Pace;

mod resources;

mod maintenance;

mod board;
use board::init;

mod config;
mod maintenance_handler;
mod servo_args;
mod status_report;
#[cfg(test)]
mod test_support;
mod usb_port;
use config::{
    FEETECH_0, Telemetry, driver, fit_servos, get_robot, robot_release, robot_tick,
    set_position_gains,
};
use maintenance_handler::handle_maintenance;

const ADAPTER_REFRESH_TICKS: u64 = 100;

fn main() {
    match servo_args::with_servo_args(FEETECH_0, std::env::args().skip(2)) {
        Ok(bus) => fit_servos(bus),
        Err(e) => {
            let _ = writeln!(std::io::stderr(), "Error: {e}");
            std::process::exit(1);
        }
    }

    let node = node_name();
    let mut shm = BridgeLink::new(ShmLink::new(&node), Instant::now());

    let mut robot = get_robot();
    let mut board = init();
    let mut telemetry = Telemetry::default();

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

    let epoch = Instant::now();
    let now_us = || epoch.elapsed().as_micros() as u32;
    let mut tick_count: u64 = 0;
    let mut faulted = false;
    let mut gains_set = false;
    let mut servo_driver = driver();

    while !stop_requested() {
        if let Some(report) = telemetry.loop_timer.begin(now_us()) {
            let _ = writeln!(std::io::stdout(), "Loop timing: {report}");
        }

        // Commands only come from a controller that writes now, and torque drops as soon
        // as it is lost. After attach or an outage the controller hands its old payload
        // over again (read() bumps command_seq too): BridgeLink keeps torque off until a
        // torque-off command, so the servos never jump to a stale goal.
        match shm.step(Instant::now(), |commands| commands.write_to(&mut robot)) {
            Some(Event::Silenced) => {
                robot.disable_torque();
                let _ = writeln!(
                    std::io::stderr(),
                    "Warning: ros2_control stopped writing to {}: torque off until rearmed, heartbeat paused",
                    shm.name()
                );
            }
            Some(Event::Detached) => {
                robot.disable_torque();
                let _ = writeln!(
                    std::io::stderr(),
                    "Warning: left shared memory {} (removed, replaced or silent): torque off",
                    shm.name()
                );
            }
            Some(Event::Resumed) => {
                let _ = writeln!(
                    std::io::stdout(),
                    "ros2_control writes to {}: torque comes back after a torque-off command",
                    shm.name()
                );
            }
            Some(Event::Attached) | None => {}
        }

        if !board.connected() && tick_count.is_multiple_of(ADAPTER_REFRESH_TICKS) {
            board.refresh();
        }

        robot_tick(
            tick_count,
            &mut robot,
            &mut servo_driver,
            &mut board,
            &mut telemetry,
        );

        if !board.connected() {
            gains_set = false;
        } else if !gains_set && tick_count.is_multiple_of(ADAPTER_REFRESH_TICKS) {
            gains_set = set_position_gains(&mut board);
        }

        if let Some(ass) = shm.serve(board.connected()) {
            ass.header()
                .state_seq
                .fetch_add(1, core::sync::atomic::Ordering::SeqCst);
            robot.sync_read_shm(ass);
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
            Pace::Wait(us) => std::thread::sleep(Duration::from_micros(us.into())),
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
    shm.release();
}
