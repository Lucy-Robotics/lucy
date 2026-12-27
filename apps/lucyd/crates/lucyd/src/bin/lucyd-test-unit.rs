use std::io::Write;
use std::net::TcpListener;
use std::path::Path;
use std::process::{Command, ExitCode};
use std::time::Duration;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let argument = |index: usize| args.get(index).map(String::as_str).unwrap_or_default();
    match argument(0) {
        "exit" => return ExitCode::from(argument(1).parse::<u8>().unwrap_or(1)),
        // Fails until the file exists: a oneshot that succeeds once a test allows it.
        "exists" => return ExitCode::from(u8::from(!Path::new(argument(1)).exists())),
        "env-is" => {
            let matches = std::env::var(argument(1)).is_ok_and(|value| value == argument(2));
            return ExitCode::from(u8::from(!matches));
        }
        "shell-hook" => {
            let Ok(activation) = std::fs::read_to_string("activation.json") else {
                eprintln!("no activation");
                return ExitCode::FAILURE;
            };
            print!("{activation}");
            return ExitCode::SUCCESS;
        }
        "sleep" => {}
        "print-env" => {
            for name in &args[1..] {
                println!("{name}={}", std::env::var(name).unwrap_or_default());
            }
        }
        "spawn-child" => {
            let mut child = Command::new(std::env::current_exe().expect("own path"))
                .arg("sleep")
                .spawn()
                .expect("spawn the child");
            std::fs::write(argument(1), child.id().to_string()).expect("write the pid file");
            println!("ready");
            let _ = std::io::stdout().flush();
            let _ = child.wait();
            return ExitCode::SUCCESS;
        }
        "listen" => {
            let listener =
                TcpListener::bind(("127.0.0.1", argument(1).parse::<u16>().expect("port")))
                    .expect("bind");
            std::mem::forget(listener);
        }
        "ignore-term" => ignore_term(),
        other => {
            eprintln!("unknown mode `{other}`");
            return ExitCode::from(2);
        }
    }
    println!("ready");
    let _ = std::io::stdout().flush();
    loop {
        std::thread::sleep(Duration::from_secs(3600));
    }
}

#[cfg(unix)]
fn ignore_term() {
    unsafe {
        libc::signal(libc::SIGTERM, libc::SIG_IGN);
    }
}

#[cfg(windows)]
fn ignore_term() {
    use windows_sys::Win32::System::Console::SetConsoleCtrlHandler;

    unsafe extern "system" fn swallow(_event: u32) -> windows_sys::core::BOOL {
        1
    }
    unsafe {
        SetConsoleCtrlHandler(Some(swallow), 1);
    }
}
