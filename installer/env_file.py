"""The .env of a clone, which sets the ports, the DDS scope and the browser of Lucy."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def load_dotenv(root: Path, env: Optional[dict] = None) -> dict:
    """Load <root>/.env without overriding real environment variables."""
    target = os.environ if env is None else env
    path = Path(root) / ".env"
    if not path.is_file():
        return target

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().removeprefix("export ").strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key, value = key.strip(), value.strip().strip("\r")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in target:
            target[key] = value
    return target
