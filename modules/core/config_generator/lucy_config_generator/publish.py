# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import tempfile
from typing import Callable
from typing import Sequence

import yaml

from .atomic_write import atomic_write_text
from .file_lock import locked_dir
from .joint_limits import JOINT_LIMITS_FILE
from .joint_limits import read_stock_limits
from .joint_limits import write_joint_limits
from .robot_paths import stock_limits_file
from .stamp import generation_stamp

SOURCE_FILE = "source.yaml"
STAMP_FILE = ".stamp"
RENDER_PREFIX = ".gen."

Render = Callable[[Path, Path, Sequence[str]], None]


@dataclass(frozen=True)
class PublishedFiles:
    folder: Path
    source_yaml: Path
    joint_limits: Path | None
    stamp: str

    def joint_limits_args(self) -> list[str]:
        if self.joint_limits is None:
            return []
        return [f"joint_limits_file:={self.joint_limits.as_posix()}"]


def _read_stamp(stamp_file: Path) -> str:
    if not stamp_file.is_file():
        return ""
    return stamp_file.read_text(encoding="utf-8").strip()


def require_unchanged(published: PublishedFiles) -> None:
    if _read_stamp(published.folder / STAMP_FILE) != published.stamp:
        raise RuntimeError(
            f"{published.folder} was rendered again from another configuration "
            "while it was being read: run the command again"
        )


def publish(
    out_dir: Path,
    *,
    source_text: str,
    package_root: Path,
    outputs: Sequence[str],
    render: Render,
    provider_dir: Path | None = None,
) -> PublishedFiles:
    data = yaml.safe_load(source_text)
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a mapping")
    stamp = generation_stamp(source_text, package_root, provider_dir)
    stamp_file = out_dir / STAMP_FILE
    source_file = out_dir / SOURCE_FILE
    limits_file = out_dir / JOINT_LIMITS_FILE
    has_limits = bool(read_stock_limits(stock_limits_file(package_root)))
    published = PublishedFiles(
        folder=out_dir,
        source_yaml=source_file,
        joint_limits=limits_file if has_limits else None,
        stamp=stamp,
    )
    expected = [source_file, *(out_dir / name for name in outputs)]
    if has_limits:
        expected.append(limits_file)

    with locked_dir(out_dir):
        for killed_render in out_dir.glob(f"{RENDER_PREFIX}*"):
            shutil.rmtree(killed_render, ignore_errors=True)
        if _read_stamp(stamp_file) == stamp and all(p.is_file() for p in expected):
            atomic_write_text(source_file, source_text)
            return published

        stamp_file.unlink(missing_ok=True)
        limits_args = write_joint_limits(limits_file, package_root, data)
        with tempfile.TemporaryDirectory(dir=out_dir, prefix=RENDER_PREFIX) as tmp:
            tmp_dir = Path(tmp)
            source = tmp_dir / SOURCE_FILE
            source.write_text(source_text, encoding="utf-8")
            render(source, tmp_dir, limits_args)
            for name in outputs:
                os.replace(tmp_dir / name, out_dir / name)
        atomic_write_text(source_file, source_text)
        atomic_write_text(stamp_file, stamp + "\n")
    return published
