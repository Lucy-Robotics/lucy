use anyhow::{bail, Result};
use lucyd_proto::{ActiveState, Event};
use tokio::sync::mpsc::UnboundedReceiver;

pub async fn settled(
    events: &mut UnboundedReceiver<Event>,
    unit: &str,
    goal: ActiveState,
) -> Result<()> {
    while let Some(event) = events.recv().await {
        let Event::State {
            unit: name,
            state,
            job,
            reason,
        } = event
        else {
            continue;
        };
        if name != unit || job.is_some() {
            continue;
        }
        if state == goal {
            return Ok(());
        }
        if state == ActiveState::Failed {
            bail!("{unit} failed: {}", reason.unwrap_or_default());
        }
    }
    bail!("lucyd closed the connection")
}

pub async fn follow(events: &mut UnboundedReceiver<Event>) {
    while let Some(event) = events.recv().await {
        match event {
            Event::State {
                unit,
                state,
                job,
                reason,
            } => {
                let job = job.map(|job| format!(" [{job}]")).unwrap_or_default();
                let reason = reason
                    .map(|reason| format!(": {reason}"))
                    .unwrap_or_default();
                println!("{unit} {state}{job}{reason}");
            }
            Event::Reloaded => println!("manifests reloaded"),
            Event::ShuttingDown => println!("lucyd is shutting down"),
        }
    }
}
