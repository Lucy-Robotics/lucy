#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sys
import tomllib
from pathlib import Path
from typing import Iterable, Optional, Set

ROOT_DIR = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root
sys.path.insert(0, str(ROOT_DIR / "installer"))

from gen_modules import innermost, module_folders
from module_selection import ROOT, catalog, resolve

MINIMAL_E2E = ["core", "cli", "poses", "random", "sensors", "teleop_hand", "inmoov_urdf", "so_arm101_urdf"]
DEFAULT_ROBOT = "so_arm101_urdf"
PANEL_E2E_ADDONS = ["poses"]
IGNORED_DIRS = ("docs/", "apps/")
PANEL_BUILD_FILES = ("control_panel/package.json", "control_panel/vite.config.ts", "control_panel/yarn.lock")
MINIMAL_PLATFORMS = [
    {"runner": "ubuntu-latest", "pixi_platform": "linux-64"},
    {"runner": "ubuntu-24.04-arm", "pixi_platform": "linux-aarch64"},
    {"runner": "macos-latest", "pixi_platform": "osx-arm64"},
    {"runner": "windows-latest", "pixi_platform": "win-64"},
]
RUNNERS = {
    "linux": "ubuntu-latest",
    "linux-arm": "ubuntu-24.04-arm",
    "macos": "macos-latest",
    "windows": "windows-latest",
}


def touched_modules(paths: Iterable[str], root: Path = ROOT) -> Optional[Set[str]]:
    folders = {mid: folder for mid, (_, folder) in module_folders(root).items()}
    touched = set()
    for path in paths:
        if path.startswith(IGNORED_DIRS) or path.endswith(".md"):
            continue
        module = innermost(root / path, folders)
        if module is None:
            return None
        touched.add(module)
    return touched


def panel_only(paths: Iterable[str]) -> bool:
    code = [p for p in paths if not p.startswith(IGNORED_DIRS) and not p.endswith(".md")]
    return bool(code) and all((p.startswith("control_panel/") or "/panel/" in p) and p not in PANEL_BUILD_FILES for p in code)


def e2e_environment(modules: Iterable[str], cat: dict, root: Path = ROOT) -> str:
    needed = {m["id"] for m in cat["modules"] if m["pixi_feature"] and m["id"] in set(modules)} | {"e2e"}
    envs = tomllib.loads((root / "pixi.toml").read_text(encoding="utf-8"))["environments"]
    fitting = [(len(e["features"]), name) for name, e in envs.items() if needed <= set(e["features"])]
    return min(fitting)[1]


def module_jobs(tested: Iterable[str], cat: dict, root: Path = ROOT) -> list:
    jobs = []
    for m in cat["modules"]:
        if m["id"] not in set(tested) or not m.get("e2e"):
            continue
        modules = resolve([m["id"], *PANEL_E2E_ADDONS, DEFAULT_ROBOT], cat)
        for platform in m["e2e"]["platforms"]:
            jobs.append({
                "name": f"{m['id']} ({platform})",
                "module": m["id"],
                "runner": RUNNERS[platform],
                "pixi_env": e2e_environment(modules, cat, root),
                "modules": ",".join(modules),
                "script": m["e2e"]["script"],
            })
    return jobs


def plan(paths: Iterable[str], cat: dict, root: Path = ROOT) -> dict:
    ids = [m["id"] for m in cat["modules"]]
    touched = touched_modules(paths, root)
    tested = set(ids) if touched is None else {mid for mid in ids if touched & set(resolve([mid], cat))}
    e2e = [mid for mid in MINIMAL_E2E if mid in tested]
    robot_ids = {m["id"] for m in cat["modules"] if m["module_type"] == "robot"}
    robots = [mid for mid in e2e if mid in robot_ids] or [DEFAULT_ROBOT]
    return {
        "run": bool(e2e),
        "modules": resolve(e2e + PANEL_E2E_ADDONS + robots, cat) if e2e else [],
        "robots": robots if e2e else [],
        "platforms": MINIMAL_PLATFORMS[:1] if panel_only(paths) else MINIMAL_PLATFORMS,
        "module_e2e": module_jobs(tested, cat, root),
    }


def main() -> None:
    args = sys.argv[1:]
    paths = ["install.py"] if args == ["--all"] else args or sys.stdin.read().split()
    result = plan(paths, catalog())
    lines = [
        f"run={str(result['run']).lower()}",
        f"modules={','.join(result['modules'])}",
        f"robots={' '.join(result['robots'])}",
        f"platforms={json.dumps(result['platforms'], separators=(',', ':'))}",
        f"module_e2e={json.dumps(result['module_e2e'], separators=(',', ':'))}",
    ]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
