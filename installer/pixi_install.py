#!/usr/bin/env python3
"""`pixi install`. Without a terminal Pixi does not say how far it is: this prints "[12/45] <package>" as they come.

    pixi_install.py [-e <environment>] [--manifest-path <pixi.toml>]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

INTERVAL = 0.5  # seconds between two lines: hundreds of small packages can come at once


def records(environment: str, manifest: Path) -> list[Path]:
    """What Pixi writes for each package once it is in place."""
    listed = subprocess.run(["pixi", "list", "--json", "--no-install", "-e", environment, "--manifest-path", str(manifest)],
                            capture_output=True, encoding="utf-8")
    folder = manifest.parent / ".pixi" / "envs" / environment / "conda-meta"
    try:
        return [folder / f"{package['name']}-{package['version']}-{package['build']}.json"
                for package in json.loads(listed.stdout) if package["kind"] == "conda"]
    except ValueError:
        return []  # `pixi install` meets the same problem, and tells it.


def main(options: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-e", dest="environment", default="default")
    parser.add_argument("--manifest-path", type=Path, default=Path("pixi.toml"))
    args = parser.parse_args(options)
    command = ["pixi", "install", *options]
    if sys.stdout.isatty():
        return subprocess.call(command)
    missing = [record for record in records(args.environment, args.manifest_path) if not record.exists()]
    total = len(missing)
    if total:
        print(f"[0/{total}] packages to install", flush=True)
    installing = subprocess.Popen(command)
    while True:
        try:
            code = installing.wait(INTERVAL)
        except subprocess.TimeoutExpired:
            code = None
        came = [record for record in missing if record.exists()]
        if came:
            missing = [record for record in missing if record not in came]
            print(f"[{total - len(missing)}/{total}] {came[-1].stem}", flush=True)
        if code is not None:
            return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
