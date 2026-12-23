# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from typing import Sequence

import yaml

from .data_dir import definition_file
from .robot_override import extended_robot
from .robot_override import overridden_definition
from .robot_paths import installed_package_root
from .robot_paths import override_file

ROBOT_FOLDERS = ("config", "description", "launch", "worlds")


def write_variant(variant_root: Path, output: Path) -> list[Path]:
    override_path = override_file(variant_root)
    own_definition = definition_file(variant_root)
    if own_definition.exists():
        raise ValueError(
            f"a variant cannot have its own {own_definition.name}: "
            f"put its changes in {override_path.name}"
        )
    override = yaml.safe_load(override_path.read_text(encoding="utf-8"))
    base_name = extended_robot(override)
    base_root = installed_package_root(base_name)
    base_definition = definition_file(base_root)
    if not base_definition.is_file():
        raise ValueError(f"extends: {base_name} has no {base_definition.name}")
    definition = overridden_definition(
        yaml.safe_load(base_definition.read_text(encoding="utf-8")), override
    )

    shutil.rmtree(output, ignore_errors=True)
    inputs = []
    for root in (base_root, variant_root):
        for folder in ROBOT_FOLDERS:
            for source in sorted((root / folder).rglob("*")):
                if source.is_file() and "__pycache__" not in source.parts:
                    target = output / source.relative_to(root)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    inputs.append(source)
    definition_file(output).write_text(
        f"# Generated from {base_name} and {override_path.name}: do not edit.\n"
        + yaml.safe_dump(definition, sort_keys=False),
        encoding="utf-8",
    )
    return inputs


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write a robot package that extends another one, and print its inputs."
    )
    parser.add_argument("variant_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        inputs = write_variant(args.variant_root, args.output)
    except (LookupError, OSError, ValueError, yaml.YAMLError) as error:
        print(f"{override_file(args.variant_root)}: {error}", file=sys.stderr)
        return 1
    print(";".join(path.as_posix() for path in inputs), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
