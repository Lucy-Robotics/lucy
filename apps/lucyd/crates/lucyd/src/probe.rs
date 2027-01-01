use std::time::Duration;

use tokio::net::TcpStream;
use tokio::process::Command;
use tokio::time::{sleep, timeout_at, Instant};

use crate::process::resolve;
use crate::unit::{Probe, UnitDef};

const TCP_RETRY: Duration = Duration::from_millis(200);
const EXEC_RETRY: Duration = Duration::from_millis(500);

pub async fn wait_ready(def: &UnitDef, deadline: Instant) -> bool {
    let Some(readiness) = &def.ready else {
        return true;
    };
    timeout_at(deadline, poll(&readiness.probe, def))
        .await
        .is_ok()
}

async fn poll(probe: &Probe, def: &UnitDef) {
    loop {
        let ready = match probe {
            Probe::Tcp(port) => TcpStream::connect(("127.0.0.1", *port)).await.is_ok(),
            Probe::Exec(argv) => exec_succeeds(argv, def).await,
        };
        if ready {
            return;
        }
        sleep(match probe {
            Probe::Tcp(_) => TCP_RETRY,
            Probe::Exec(_) => EXEC_RETRY,
        })
        .await;
    }
}

async fn exec_succeeds(argv: &[String], def: &UnitDef) -> bool {
    Command::new(resolve(&argv[0], &def.env))
        .args(&argv[1..])
        .current_dir(&def.cwd)
        .envs(&def.env)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .kill_on_drop(true)
        .status()
        .await
        .is_ok_and(|status| status.success())
}
