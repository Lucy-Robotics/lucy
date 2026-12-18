mod app;
mod keys;
mod launch;
mod net;
mod rows;
mod ui;

use std::net::SocketAddr;
use std::path::PathBuf;

use anyhow::Result;
use clap::Parser;
use crossterm::event::EventStream;
use futures::StreamExt;
use lucyd_proto::address::find_workspace;
use tokio::sync::mpsc::unbounded_channel;

use app::{App, Input};
use net::Target;

#[derive(Parser)]
#[command(version, about = "Terminal interface for lucyd")]
struct Cli {
    #[arg(long)]
    address: Option<SocketAddr>,
    #[arg(long)]
    workspace: Option<PathBuf>,
}

#[tokio::main]
async fn main() -> Result<()> {
    let cli = Cli::parse();
    let target = match cli.address {
        Some(address) => Target::Fixed(address),
        None => Target::Workspace(
            cli.workspace
                .or_else(|| find_workspace(&std::env::current_dir().ok()?)),
        ),
    };
    let (inputs, mut received) = unbounded_channel();
    let commands = net::spawn(target, inputs);
    let mut terminal = ratatui::init();
    let mut keys = EventStream::new();
    let mut app = App::default();
    let outcome = loop {
        if let Err(error) = terminal.draw(|frame| ui::draw(frame, &app)) {
            break Err(error.into());
        }
        let input = tokio::select! {
            Some(event) = keys.next() => match event.ok().and_then(keys::key_of) {
                Some(key) => Input::Key(key),
                None => continue,
            },
            Some(input) = received.recv() => input,
            else => break Ok(()),
        };
        for command in app.update(input) {
            let _ = commands.send(command);
        }
        if !app.running {
            break Ok(());
        }
    };
    ratatui::restore();
    outcome
}
