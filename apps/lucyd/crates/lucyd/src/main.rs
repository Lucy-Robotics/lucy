use std::net::SocketAddr;
use std::path::PathBuf;
use std::process::ExitCode;

use anyhow::{Context, Result};
use clap::{Parser, Subcommand};
use lucyd::daemon;
use lucyd::registry::Registry;
use lucyd_proto::address::{default_address, default_ws_address, find_workspace};
use tracing_subscriber::EnvFilter;

#[derive(Parser)]
#[command(version, about = "Lucy module and unit daemon")]
struct Cli {
    #[arg(long, global = true)]
    workspace: Option<PathBuf>,
    #[command(subcommand)]
    command: Action,
}

#[derive(Subcommand)]
enum Action {
    Run {
        #[arg(long, env = "LUCYD_LISTEN")]
        listen: Option<SocketAddr>,
        /// WebSocket address for browsers, e.g. the control panel.
        #[arg(long, env = "LUCYD_WS_LISTEN")]
        ws_listen: Option<SocketAddr>,
        /// Second WebSocket address, off by default, for the reverse proxy of a public website:
        /// its visitors can only switch the emulated robot.
        #[arg(long, env = "LUCYD_PUBLIC_LISTEN")]
        public_listen: Option<SocketAddr>,
    },
    Check,
}

fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .with_writer(std::io::stderr)
        .log_internal_errors(false)
        .with_env_filter(
            EnvFilter::try_from_env("LUCYD_LOG").unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();
    match execute(Cli::parse()) {
        Ok(code) => code,
        Err(error) => {
            eprintln!("lucyd: {error:#}");
            ExitCode::FAILURE
        }
    }
}

fn execute(cli: Cli) -> Result<ExitCode> {
    let workspace = match cli.workspace {
        Some(dir) => dir,
        None => find_workspace(&std::env::current_dir()?)
            .context("no Lucy workspace found, pass --workspace")?,
    };
    match cli.command {
        Action::Run {
            listen,
            ws_listen,
            public_listen,
        } => {
            let runtime = tokio::runtime::Runtime::new()?;
            runtime.block_on(daemon::run(
                &workspace,
                listen.unwrap_or_else(default_address),
                Some(ws_listen.unwrap_or_else(default_ws_address)),
                public_listen,
            ))?;
            Ok(ExitCode::SUCCESS)
        }
        Action::Check => check(&workspace),
    }
}

fn check(workspace: &std::path::Path) -> Result<ExitCode> {
    let registry = Registry::load(workspace)?;
    let problems = registry.check();
    for problem in &problems {
        println!("{problem}");
    }
    let units = registry.unit_names().count();
    if problems.is_empty() {
        println!("{units} units in {} modules: ok", registry.modules.len());
        Ok(ExitCode::SUCCESS)
    } else {
        Ok(ExitCode::FAILURE)
    }
}
