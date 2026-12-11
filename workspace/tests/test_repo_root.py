"""Every repo-root constant must point at the directory holding pixi.toml.

workspace/ sits one level below the repo root, so a root computed with one
parent too few lands in workspace/ and silently misses install/, .env, .pixi/.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

WS = Path(__file__).resolve().parents[1]
SCRIPTS = WS / "scripts"
for p in (str(WS), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import install  # noqa: E402
from launcher import constants  # noqa: E402


def _script(name):
    spec = importlib.util.spec_from_file_location(f"repo_root_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _python_roots():
    yield "install.ROOT", install.ROOT
    yield "launcher.constants.REPO_ROOT", constants.REPO_ROOT
    for name in ("ci_colcon_test", "ci_stack", "pixi_lucy_launch", "ci_core_bringup_test",
                 "clean", "pixi_colcon_build"):
        yield f"{name}.ROOT", _script(name).ROOT
    yield "firmware_flash_mega.WORKSPACE_ROOT", _script("firmware_flash_mega").WORKSPACE_ROOT
    yield "firmware_flash.UF2_DIR", _script("firmware_flash").UF2_DIR.parents[4]
    yield "macos.warm_up root", (SCRIPTS / "macos" / "warm_up.py").resolve().parents[3]


@pytest.mark.parametrize("name,root", list(_python_roots()))
def test_python_repo_roots_hold_pixi_toml(name, root):
    assert (Path(root) / "pixi.toml").is_file(), f"{name} = {root}"


def test_launcher_workspace_root_stays_on_its_siblings():
    assert (constants.WORKSPACE_ROOT / "config" / "launcher_config.json").is_file()
    assert constants.REPO_ROOT == constants.WORKSPACE_ROOT.parent


@pytest.mark.skipif(sys.platform == "win32", reason="bash scripts")
@pytest.mark.parametrize("script,var", [
    ("ci_colcon_test.sh", "ROOT"), ("ci_tmux_launcher_smoke.sh", "ROOT"), ("nix_gl_env.sh", "ROOT"),
    ("pixi_dev_shell.sh", "ROOT"), ("pixi_gui_launch.sh", "ROOT"), ("pixi_lucy_launch.sh", "ROOT"),
    ("macos_link_workspace_libs.sh", "WS"), ("detect_jetson.sh", "_LUCY_WS_ROOT"),
    ("build_local_realsense.sh", "WORKSPACE_ROOT"),
])
def test_shell_repo_roots_hold_pixi_toml(script, var):
    # Evaluate only the root assignment line, not the whole script.
    text = (SCRIPTS / script).read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith(f"{var}="))
    line = line.replace("${BASH_SOURCE[0]}", str(SCRIPTS / script))
    out = subprocess.run(["bash", "-c", f'SCRIPT_DIR="{SCRIPTS}"; {line}; printf %s "${var}"'],
                         capture_output=True, text=True, check=True).stdout
    assert (Path(out) / "pixi.toml").is_file(), f"{script} {var} = {out}"
