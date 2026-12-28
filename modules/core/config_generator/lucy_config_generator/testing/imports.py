# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def _imports(source: Path) -> set[Path]:
    found = set()
    for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            module = node.module.removeprefix("lucy_config_generator.")
            if (PACKAGE / f"{module}.py").is_file():
                found.add(PACKAGE / f"{module}.py")
    return found


def reachable_modules(*sources: Path) -> set[str]:
    pending, used = [path for source in sources for path in _imports(source)], set()
    while pending:
        path = pending.pop()
        if path.name not in used:
            used.add(path.name)
            pending.extend(_imports(path))
    return used
