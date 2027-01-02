# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import hashlib
from pathlib import Path

from .definition import META_KEY
from .robot_paths import robot_description_paths
from .robot_paths import stock_limits_file
from .root_blocks import strip_root_block


def _package_files(package_dir: Path) -> dict[str, Path]:
    return {
        f"{package_dir.name}/{path.relative_to(package_dir).as_posix()}": path
        for pattern in ("*.py", "templates/*.j2")
        for path in package_dir.glob(pattern)
    }


def _robot_files(package_root: Path) -> dict[str, Path]:
    urdf_xacro, base_path = robot_description_paths(package_root)
    files = {"urdf": urdf_xacro, "stock_limits": stock_limits_file(package_root)}
    for pattern in ("*.xacro", "*.urdf"):
        for path in base_path.rglob(pattern):
            files[f"description/{path.relative_to(base_path).as_posix()}"] = path
    return {label: path for label, path in files.items() if path.is_file()}


def generation_stamp(
    source_text: str, package_root: Path, provider_dir: Path | None = None
) -> str:
    files = {
        **_robot_files(package_root),
        **_package_files(Path(__file__).resolve().parent),
        **(_package_files(provider_dir) if provider_dir else {}),
    }
    digest = hashlib.sha256(strip_root_block(source_text, META_KEY).encode("utf-8"))
    for label, path in sorted(files.items()):
        content = path.read_bytes()
        digest.update(f"\0{label}\0{len(content)}\0".encode("utf-8"))
        digest.update(content)
    return digest.hexdigest()
