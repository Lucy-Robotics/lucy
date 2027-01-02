"""Every repo-root constant must point at the directory holding pixi.toml.

Scripts sit one to four levels below the repo root (installer/, launcher/scripts/,
.github/scripts/, modules/backends/hardware/scripts/), so a root computed with one parent
too few lands in a subfolder and silently misses install/, .env, .pixi/.
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
INSTALLER = REPO / "installer"
LAUNCH_SCRIPTS = REPO / "launcher" / "scripts"
CI_SCRIPTS = REPO / ".github" / "scripts"
HW_SCRIPTS = REPO / "modules" / "backends" / "hardware" / "scripts"
for p in (str(REPO), str(INSTALLER), str(CI_SCRIPTS), str(HW_SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import install  # noqa: E402
from launcher import constants  # noqa: E402


def _script(path):
    spec = importlib.util.spec_from_file_location(f"repo_root_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _python_roots():
    yield "install.ROOT", install.ROOT
    yield "launcher.constants.REPO_ROOT", constants.REPO_ROOT
    for path in (INSTALLER / "clean.py", INSTALLER / "pixi_colcon_build.py", LAUNCH_SCRIPTS / "pixi_lucy_launch.py",
                 CI_SCRIPTS / "ci_colcon_test.py", CI_SCRIPTS / "ci_stack.py",
                 CI_SCRIPTS / "ci_core_bringup_test.py"):
        yield f"{path.name} ROOT", _script(path).ROOT
    yield "firmware_flash_mega.ROOT", _script(HW_SCRIPTS / "firmware_flash_mega.py").ROOT
    yield "firmware_flash.UF2_DIR", _script(HW_SCRIPTS / "firmware_flash.py").UF2_DIR.parents[4]
    yield "macos.warm_up root", (INSTALLER / "macos" / "warm_up.py").resolve().parents[2]


@pytest.mark.parametrize("name,root", list(_python_roots()))
def test_python_repo_roots_hold_pixi_toml(name, root):
    assert (Path(root) / "pixi.toml").is_file(), f"{name} = {root}"


def test_launcher_root_holds_its_config_and_sits_in_the_repo_root():
    assert (constants.LAUNCHER_ROOT / "config" / "launcher_config.json").is_file()
    assert constants.REPO_ROOT == constants.LAUNCHER_ROOT.parent == REPO


@pytest.mark.skipif(sys.platform == "win32", reason="bash scripts do not run on Windows")
@pytest.mark.parametrize("script,var", [
    (CI_SCRIPTS / "ci_colcon_test.sh", "ROOT"), (CI_SCRIPTS / "ci_tmux_launcher_smoke.sh", "ROOT"),
    (LAUNCH_SCRIPTS / "nix_gl_env.sh", "ROOT"), (LAUNCH_SCRIPTS / "pixi_dev_shell.sh", "ROOT"),
    (LAUNCH_SCRIPTS / "pixi_gui_launch.sh", "ROOT"), (LAUNCH_SCRIPTS / "pixi_lucy_launch.sh", "ROOT"),
    (INSTALLER / "macos" / "link_workspace_libs.sh", "ROOT"), (LAUNCH_SCRIPTS / "detect_jetson.sh", "_LUCY_WS_ROOT"),
    (INSTALLER / "build_local_realsense.sh", "ROOT"), (REPO / "launch_lucy.sh", "REPO_ROOT"),
], ids=lambda v: v.name if isinstance(v, Path) else v)
def test_shell_repo_roots_hold_pixi_toml(script, var):
    # Evaluate only the root assignment line, not the whole script.
    text = script.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith(f"{var}="))
    line = line.replace("${BASH_SOURCE[0]}", str(script))
    out = subprocess.run(["bash", "-c", f'SCRIPT_DIR="{script.parent}"; {line}; printf %s "${var}"'],
                         capture_output=True, text=True, check=True).stdout
    assert (Path(out) / "pixi.toml").is_file(), f"{script.name} {var} = {out}"


def test_the_root_lucy_wrapper_runs_an_existing_script():
    script = re.search(r'^exec .*"\$\(dirname "\$0"\)/([^"]+)"', (REPO / "lucy").read_text(), re.M).group(1)
    assert (REPO / script).is_file(), script
