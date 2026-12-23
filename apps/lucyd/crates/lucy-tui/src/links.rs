use std::io;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use tokio::net::TcpStream;

const SERVER_TIMEOUT: Duration = Duration::from_secs(60);

pub fn open(url: &str) -> bool {
    opener().is_some_and(|opener| launch(opener, url).is_ok())
}

fn opener() -> Option<&'static str> {
    if cfg!(target_os = "macos") {
        return Some("open");
    }
    if cfg!(windows) {
        return Some("explorer");
    }
    let desktop = ["DISPLAY", "WAYLAND_DISPLAY"]
        .iter()
        .any(|name| std::env::var_os(name).is_some_and(|value| !value.is_empty()));
    desktop.then_some("xdg-open")
}

fn launch(opener: &str, url: &str) -> io::Result<()> {
    let mut command = Command::new(opener);
    command
        .arg(url)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(&mut command, 0);
    let mut child = command.spawn()?;
    std::thread::spawn(move || child.wait());
    Ok(())
}

pub async fn answers(url: &str) -> bool {
    let Some(address) = address(url) else {
        return true;
    };
    let deadline = Instant::now() + SERVER_TIMEOUT;
    while Instant::now() < deadline {
        if TcpStream::connect(address).await.is_ok() {
            return true;
        }
        tokio::time::sleep(Duration::from_millis(250)).await;
    }
    false
}

fn address(url: &str) -> Option<&str> {
    let (_, rest) = url.split_once("://")?;
    let host = rest.split('/').next()?;
    host.contains(':').then_some(host)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_url_with_a_port_is_waited_for() {
        assert_eq!(address("http://localhost:4004/a"), Some("localhost:4004"));
        assert_eq!(address("https://github.com/Lucy-Robotics/lucy"), None);
    }
}
