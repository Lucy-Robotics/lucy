mod app;
mod catalog;
mod headless;
mod keys;
mod last_robot;
mod launch;
mod links;
mod net;
mod rows;
mod ui;

use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::time::Duration;

use anyhow::{bail, Result};
use clap::Parser;
use crossterm::event::EventStream;
use futures::StreamExt;
use lucyd_proto::address::find_workspace;
use tokio::sync::mpsc::unbounded_channel;

use app::{App, Input};
use net::Target;

const TICK: Duration = Duration::from_millis(250);

#[derive(Parser)]
#[command(version, about = "Terminal interface for lucyd")]
struct Cli {
    #[arg(long)]
    address: Option<SocketAddr>,
    #[arg(long)]
    workspace: Option<PathBuf>,
}

fn is_set(variable: &str) -> bool {
    std::env::var(variable)
        .is_ok_and(|value| matches!(value.to_lowercase().as_str(), "1" | "true" | "yes"))
}

fn load_last_robot(app: &mut App, file: &Path) {
    match last_robot::load(file) {
        Ok(last) => app.launch.last = last,
        Err(error) => app.warn(format!("cannot read {}: {error}", file.display()), 10),
    }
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
    let connection = net::connect(target.address()).await?;
    let last_robot_file = last_robot::file(&connection.workspace);
    let headless_file = headless::file(&connection.workspace);
    let (inputs, mut received) = unbounded_channel();
    let commands = net::spawn(connection, inputs.clone());
    let mut terminal = ratatui::init();
    let mut keys = EventStream::new();
    let mut app = App::default();
    app.launch.panel_url = std::env::var("LUCY_PANEL_URL").ok();
    app.launch.panel_network_urls = std::env::var("LUCY_PANEL_NETWORK_URLS")
        .map(|urls| urls.split_whitespace().map(String::from).collect())
        .unwrap_or_default();
    app.launch.open_panel_at_launch = !["CI", "LUCY_NO_OPEN"].into_iter().any(is_set);
    load_last_robot(&mut app, &last_robot_file);
    app.launch.headless = headless_file.exists();
    let outcome = loop {
        if let Ok(size) = terminal.size() {
            app.fit(ui::launch_height(size.height));
        }
        if let Err(error) = terminal.draw(|frame| ui::draw(frame, &app)) {
            break Err(error.into());
        }
        let input = tokio::select! {
            Some(event) = keys.next() => match event.ok().and_then(keys::key_of) {
                Some(key) => Input::Key(key),
                None => continue,
            },
            Some(input) = received.recv() => input,
            () = tokio::time::sleep(TICK), if app.has_timed_text() => Input::Tick,
            else => break Ok(()),
        };
        let was_headless = app.launch.headless;
        let asked = app.update(input);
        // Before the commands: the window reads it when it starts.
        if app.launch.headless != was_headless {
            if let Err(error) = headless::save(&headless_file, app.launch.headless) {
                let file = headless_file.display();
                app.warn(format!("cannot write {file}: {error}"), 10);
            }
        }
        for command in asked {
            let _ = commands.send(command);
        }
        if let (true, Some(last)) = (app.launch.last_changed, &app.launch.last) {
            app.launch.last_changed = false;
            if let Err(error) = last_robot::save(&last_robot_file, last) {
                let file = last_robot_file.display();
                app.warn(format!("cannot write {file}: {error}"), 10);
            }
        }
        if let Some(page) = app.launch.open.take() {
            let (url, inputs) = (app.page_url(page).to_string(), inputs.clone());
            tokio::spawn(async move {
                let opened = links::answers(&url).await && links::open(&url);
                let _ = inputs.send(Input::Opened { page, opened });
            });
        }
        if !app.running {
            break Ok(());
        }
    };
    ratatui::restore();
    if app.lost_lucyd {
        bail!("lucyd stopped, so lucy-tui closed");
    }
    outcome
}
