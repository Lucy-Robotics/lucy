mod print;
mod robot;
mod wait;

use std::net::SocketAddr;
use std::path::{Path, PathBuf};

use anyhow::{bail, Result};
use clap::{Parser, Subcommand};
use lucyd_proto::address::{daemon_address, find_workspace, runtime_dir};
use lucyd_proto::{ActiveState, Client, Command, Reply};

#[derive(Parser)]
#[command(version, about = "Drive the lucyd daemon")]
struct Cli {
    #[arg(long, global = true)]
    address: Option<SocketAddr>,
    #[arg(long, global = true)]
    workspace: Option<PathBuf>,
    #[command(subcommand)]
    action: Action,
}

#[derive(Subcommand)]
enum Action {
    Status,
    List,
    Get {
        unit: String,
    },
    Tree {
        unit: String,
    },
    Start {
        unit: String,
        /// Argument of the instance, once per argument and in order (`%1`, `%2`, ... in the
        /// template), e.g. the robot module id. Same as `<template>@<arg>:<arg>`.
        #[arg(long = "arg", value_name = "ARG")]
        args: Vec<String>,
        #[arg(long)]
        wait: bool,
    },
    Stop {
        unit: String,
        #[arg(long)]
        wait: bool,
    },
    Restart {
        unit: String,
        #[arg(long)]
        wait: bool,
    },
    /// Print the shell exports that let the ROS tools see a running robot:
    /// `eval "$(lucyctl env)"`. Name the robot when several run.
    Env {
        instance: Option<String>,
    },
    Reload,
    Shutdown,
    Watch,
}

#[tokio::main]
async fn main() -> Result<()> {
    let cli = Cli::parse();
    let address = cli.address.unwrap_or_else(|| {
        let workspace = cli
            .workspace
            .clone()
            .or_else(|| find_workspace(&std::env::current_dir().ok()?));
        daemon_address(workspace.as_deref())
    });
    let (client, mut events) = Client::connect(address).await?;
    let hello = client.hello().await?;
    match cli.action {
        Action::Status => {
            if let Reply::Hello {
                daemon_version,
                workspace,
                phase,
                ..
            } = hello
            {
                println!("lucyd {daemon_version} on {address}, {phase}, workspace {workspace}");
            }
        }
        Action::List => {
            if let Reply::Modules { modules } = client.request(Command::List).await? {
                print::modules(&modules);
            }
        }
        Action::Get { unit } => {
            if let Reply::Unit { unit } = client.request(Command::Get { unit }).await? {
                print::detail(&unit);
            }
        }
        Action::Tree { unit } => {
            if let Reply::Tree { root } = client.request(Command::Tree { unit }).await? {
                print::tree(&root);
            }
        }
        Action::Start { unit, args, wait } => {
            run_job(
                &client,
                &mut events,
                Command::Start {
                    unit: unit.clone(),
                    args,
                },
                wait.then_some((unit, ActiveState::Active)),
            )
            .await?
        }
        Action::Restart { unit, wait } => {
            run_job(
                &client,
                &mut events,
                Command::Restart { unit: unit.clone() },
                wait.then_some((unit, ActiveState::Active)),
            )
            .await?
        }
        Action::Stop { unit, wait } => {
            run_job(
                &client,
                &mut events,
                Command::Stop { unit: unit.clone() },
                wait.then_some((unit, ActiveState::Inactive)),
            )
            .await?
        }
        Action::Env { instance } => {
            let Reply::Hello { workspace, .. } = hello else {
                bail!("unexpected reply to hello");
            };
            let Reply::Instances { instances } = client.request(Command::Instances).await? else {
                bail!("unexpected reply to instances");
            };
            let running: Vec<String> = instances.into_iter().map(|i| i.instance).collect();
            let Some(instance) = robot::choose(&running, instance)? else {
                return Ok(());
            };
            let config = runtime_dir(Path::new(&workspace))
                .join(instance)
                .join("zenoh_client.json");
            print!("{}", print::ros_exports(&config));
        }
        Action::Reload => {
            client.request(Command::Reload).await?;
        }
        Action::Shutdown => {
            client.request(Command::Shutdown).await?;
        }
        Action::Watch => {
            client.request(Command::Subscribe).await?;
            wait::follow(&mut events).await;
            bail!("lucyd closed the connection");
        }
    }
    Ok(())
}

async fn run_job(
    client: &Client,
    events: &mut tokio::sync::mpsc::UnboundedReceiver<lucyd_proto::Event>,
    command: Command,
    wait_for: Option<(String, ActiveState)>,
) -> Result<()> {
    if wait_for.is_some() {
        client.request(Command::Subscribe).await?;
    }
    let reply = client.request(command).await?;
    if let Some((asked, goal)) = wait_for {
        // lucyd names the instance when the start only gives its arguments.
        let unit = match reply {
            Reply::Started { unit } => unit,
            _ => asked,
        };
        if let Reply::Unit { unit: detail } =
            client.request(Command::Get { unit: unit.clone() }).await?
        {
            if detail.summary.state == goal && detail.summary.job.is_none() {
                return Ok(());
            }
        }
        wait::settled(events, &unit, goal).await?;
    }
    Ok(())
}
