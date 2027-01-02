#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Iterable, Optional, Set

ROOT_DIR = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root
sys.path.insert(0, str(ROOT_DIR / "installer"))

from ci_platforms import PLATFORMS, platforms_for
from gen_modules import innermost, module_folders
from module_selection import ROOT, catalog, resolve

MINIMAL_E2E = ["core", "cli", "poses", "random", "reset", "sensors", "teleop_hand", "inmoov_urdf", "so_arm101_urdf"]
DEFAULT_ROBOT = "so_arm101_urdf"
PANEL_E2E_ADDONS = ["poses", "reset"]
PANEL = "control_panel"
MINIMAL_BACKEND = "emulator"
LAUNCH_MODULE = "lucy"
CORE = "core"
IGNORED_DIRS = ("docs/", "apps/")
IGNORED_NAMES = (".gitignore", "LICENSE", "codecov.yml", "dependabot.yml")
E2E_WORKFLOWS = (".github/workflows/e2e-minimal.yml", ".github/workflows/e2e-modules.yml")
TWO_CLIENTS_CODE = (
    ".github/scripts/ci_two_clients.py",
    "control_panel/src/Pages/RobotControlPanel.tsx",
    "control_panel/src/Services/api/jointFrame.ts",
    "control_panel/src/Services/api/robotStream.ts",
    "control_panel/src/Services/ros/handlers/ControlMode.handler.ts",
    "control_panel/src/Services/ros/handlers/JointState.handler.ts",
    "control_panel/src/Services/ros/ros.service.ts",
    "control_panel/src/Services/ros/subscribeTopic.ts",
    "control_panel/src/Services/ros/takeControlFromCurrentPose.ts",
    "control_panel/src/Utils/clientIdentity.ts",
    "control_panel/src/Utils/jointFeedback.utils.ts",
    "modules/core/api/src/bridge/",
    "modules/core/api/src/controllers.rs",
    "modules/core/api/src/robot.rs",
    "modules/core/api/src/ros_link.rs",
    "modules/core/api/src/routes.rs",
    "modules/core/api/src/stream.rs",
    "modules/core/api/src/trajectories.rs",
    "modules/core/config_pipeline/lucy_config_pipeline/core/control_arbitration.py",
    "modules/core/config_pipeline/lucy_config_pipeline/ros/client_registry_node.py",
    "modules/core/module.toml",
    "modules/core/msgs/srv/ClientControl.srv",
)
UNIT_TEST = re.compile(r"(^|/)tests?/.*\.(py|ts)$")


def can_break_e2e(path: str) -> bool:
    if path.startswith(".github/workflows/"):
        return path in E2E_WORKFLOWS
    return not (
        path.startswith(IGNORED_DIRS)
        or path.endswith(".md")
        or path.rsplit("/", 1)[-1] in IGNORED_NAMES
        or UNIT_TEST.search(path)
    )


def changed_modules(paths: Iterable[str], root: Path = ROOT) -> Set[Optional[str]]:
    folders = {mid: folder for mid, (_, folder) in module_folders(root).items()}
    return {innermost(root / path, folders) for path in paths}


def touched_modules(paths: Iterable[str], root: Path = ROOT) -> Optional[Set[str]]:
    changed = changed_modules(paths, root)
    return None if None in changed else changed


def e2e_environment(modules: Iterable[str], cat: dict, root: Path = ROOT) -> str:
    needed = {m["id"] for m in cat["modules"] if m["pixi_feature"] and m["id"] in set(modules)} | {"e2e"}
    envs = tomllib.loads((root / "pixi.toml").read_text(encoding="utf-8"))["environments"]
    fitting = [(len(e["features"]), name) for name, e in envs.items() if needed <= set(e["features"])]
    return min(fitting)[1]


def modules_needing_their_e2e(changed: Set[Optional[str]], cat: dict) -> Set[str]:
    needing = set()
    for m in cat["modules"]:
        drives_with = {*m["requires"], LAUNCH_MODULE} - {CORE} if m["module_type"] == "robot" else set()
        if changed & {m["id"], *drives_with}:
            needing.add(m["id"])
    return needing


def module_jobs(tested: Iterable[str], platforms: Iterable[str], cat: dict, root: Path = ROOT) -> list:
    jobs = []
    for m in cat["modules"]:
        if m["id"] not in set(tested) or not m.get("e2e"):
            continue
        backend = [MINIMAL_BACKEND] if m["module_type"] == "robot" else []
        modules = resolve([m["id"], PANEL, *backend, *PANEL_E2E_ADDONS, DEFAULT_ROBOT], cat)
        for platform in [p for p in m["e2e"]["platforms"] if p in set(platforms)]:
            jobs.append({
                "name": f"{m['id']} ({platform})",
                "module": m["id"],
                "runner": PLATFORMS[platform]["runner"],
                "pixi_env": e2e_environment(modules, cat, root),
                "modules": ",".join(modules),
                "script": m["e2e"]["script"],
            })
    return jobs


def plan(
    paths: Iterable[str], cat: dict, root: Path = ROOT, everything: bool = False, on: Iterable[str] = PLATFORMS
) -> dict:
    paths = [p for p in paths if can_break_e2e(p)]
    ids = [m["id"] for m in cat["modules"]]
    touched = None if everything else touched_modules(paths, root)
    tested = set(ids) if touched is None else {mid for mid in ids if touched & set(resolve([mid], cat))}
    if touched is not None and PANEL in touched:
        tested = set(ids)
    if touched is not None and MINIMAL_BACKEND in touched:
        tested |= set(MINIMAL_E2E)
    e2e = [mid for mid in MINIMAL_E2E if mid in tested]
    robot_ids = {m["id"] for m in cat["modules"] if m["module_type"] == "robot"}
    robots = [mid for mid in e2e if mid in robot_ids] or [DEFAULT_ROBOT]
    platforms = list(on) if everything else platforms_for(paths)
    module_e2e = ids if everything else modules_needing_their_e2e(changed_modules(paths, root), cat)
    return {
        "run": bool(e2e),
        "modules": resolve(e2e + [MINIMAL_BACKEND, PANEL] + PANEL_E2E_ADDONS + robots, cat) if e2e else [],
        "robots": robots if e2e else [],
        "platforms": [PLATFORMS[p] for p in platforms],
        "two_clients": everything or any(p.startswith(TWO_CLIENTS_CODE) for p in paths),
        "module_e2e": module_jobs(module_e2e, platforms, cat, root),
    }


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["--all"]:
        result = plan([], catalog(), everything=True, on=args[1:] or PLATFORMS)
    else:
        result = plan(args or sys.stdin.read().split(), catalog())
    lines = [
        f"run={str(result['run']).lower()}",
        f"modules={','.join(result['modules'])}",
        f"robots={' '.join(result['robots'])}",
        f"platforms={json.dumps(result['platforms'], separators=(',', ':'))}",
        f"two_clients={str(result['two_clients']).lower()}",
        f"module_e2e={json.dumps(result['module_e2e'], separators=(',', ':'))}",
    ]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
