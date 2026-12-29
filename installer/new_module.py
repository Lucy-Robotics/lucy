"""Write the example a maker starts a module from: a robot, an addon of the Control Panel, or a program."""

from __future__ import annotations

import argparse
import re
from collections.abc import Container
from pathlib import Path

EXAMPLES = Path(__file__).with_name("examples")
FOLDERS = {"robot": "robots", "addon": "addons", "program": "addons"}
NAME = re.compile(r"[a-z][a-z0-9_]*")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("kind", choices=FOLDERS, help="a robot, an addon with its buttons in the Control Panel, "
                                                      "or a Python program that starts with the robot")
    parser.add_argument("name", help="lowercase letters, digits and _, like my_arm")


def create(kind: str, name: str, modules: Path, taken: Container[str]) -> Path:
    """Copy the example of this kind into `modules`, under its new name. `taken` holds the names of Lucy's modules."""
    if not NAME.fullmatch(name):
        raise ValueError(f"{name} is not a module name: use lowercase letters, digits and _, like my_{kind}")
    if name in taken:
        raise ValueError(f"Lucy already has a module named {name}")
    folder = modules / FOLDERS[kind] / name
    if folder.exists():
        raise ValueError(f"{folder} already exists")
    title = name.replace("_", " ").title()
    names = {f"example_{kind}": name, f"Example {kind.title()}": title,
             f"Example{kind.title()}": title.replace(" ", "")}
    for example in (path for path in (EXAMPLES / kind).rglob("*") if path.is_file()):
        if example.parent.name == "__pycache__":  # The package manager compiles the example program.
            continue
        text = example.read_text(encoding="utf-8")
        for old, new in names.items():
            text = text.replace(old, new)
        target = folder / example.relative_to(EXAMPLES / kind)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return folder
