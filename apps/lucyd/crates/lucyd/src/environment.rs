use std::collections::BTreeMap;
use std::path::Path;
use std::process::Stdio;
use std::time::Duration;

use serde::Deserialize;
use tokio::process::Command;
use tokio::time::timeout;

use crate::manifest::installed_environment;

const ACTIVATION_TIMEOUT: Duration = Duration::from_secs(60);

pub type Environment = BTreeMap<String, String>;

#[derive(Deserialize)]
struct Activation {
    environment_variables: Environment,
}

pub async fn activated(workspace: &Path) -> Result<Environment, String> {
    let manifest = workspace.join("pixi.toml");
    let Some(pixi) = std::env::var_os("PIXI_EXE").filter(|_| manifest.is_file()) else {
        return Ok(Environment::new());
    };
    let mut command = Command::new(pixi);
    command
        .args(["shell-hook", "--json", "--as-is", "--manifest-path"])
        .arg(manifest)
        .current_dir(workspace)
        .stdin(Stdio::null())
        .kill_on_drop(true);
    if let Some(name) = installed_environment(workspace).map_err(|e| e.to_string())? {
        command.args(["--environment", &name]);
    }
    let failed = |reason: String| format!("cannot activate the Pixi environment: {reason}");
    let output = timeout(ACTIVATION_TIMEOUT, command.output())
        .await
        .map_err(|_| failed(format!("no answer after {ACTIVATION_TIMEOUT:?}")))?
        .map_err(|error| failed(error.to_string()))?;
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(failed(stderr.trim().to_string()));
    }
    serde_json::from_slice::<Activation>(&output.stdout)
        .map(|activation| activation.environment_variables)
        .map_err(|error| failed(error.to_string()))
}
