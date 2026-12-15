"""launcher_config.json commands are written relative to launcher/ (`bash scripts/...`)."""

from launcher.constants import CONFIG_DIR
from launcher.shell import run_shell_command


def test_readiness_scripts_resolve_whatever_the_caller_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # CI drivers run from the repo root, not launcher/
    assert run_shell_command("test -f scripts/port_open.sh", capture_output=True)


def test_every_relative_script_in_the_launcher_config_exists():
    config = (CONFIG_DIR / "launcher_config.json").read_text()
    for word in config.split():
        script = word.strip("\"'")
        if script.startswith("scripts/"):
            assert (CONFIG_DIR.parent / script).is_file(), script
