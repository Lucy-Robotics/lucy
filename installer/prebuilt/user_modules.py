"""Load the modules of the user into an installed Lucy.

They live in modules/ of the install folder, which an update never touches. Lucy reads its own folder, which
an update replaces, so each one is linked there and added to the catalog.
"""

from __future__ import annotations

import json
import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.unlinked_write import write_text_unlinked  # noqa: E402
from module_manifest import TYPES, api_routes, display_name, read_manifest  # noqa: E402

LUCY = Path(os.environ["LUCY_ROOT"])
MODULES = Path(os.environ["PIXI_PROJECT_ROOT"], "modules")
CATALOG = LUCY / "installer" / "modules.json"
INSTALLED = LUCY / ".lucy" / "installed.json"


def folders() -> list[Path]:
    return [manifest.parent for kind in TYPES for manifest in sorted(MODULES.glob(f"{kind}/*/module.toml"))]


def catalog_entry(folder: Path) -> dict:
    data = read_manifest(folder / "module.toml")
    module_type = TYPES[folder.parent.name]
    return {"id": folder.name, "name": display_name(str(folder), module_type, data.get("name"), folder.name),
            "description": data.get("summary", ""), "module_type": module_type,
            "api": api_routes(str(folder), data.get("api", {})),
            "path": folder.relative_to(MODULES.parent).as_posix(), "user": True}


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def link(path: Path, folder: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(folder), str(path))  # A symbolic link needs administrator rights.
    else:
        path.symlink_to(folder)


def is_loaded(folder: Path) -> bool:
    return is_link(LUCY / folder.relative_to(MODULES.parent))


def unlink_all() -> None:
    for path in (path for kind in TYPES for path in LUCY.glob(f"modules/{kind}/*")):
        if is_link(path):
            path.unlink()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def names_of_lucy() -> set[str]:
    return {module["id"] for module in read_json(CATALOG)["modules"] if not module.get("user")}


def write_json(path: Path, data: dict) -> None:
    write_text_unlinked(path, json.dumps(data, indent=2) + "\n")


def load() -> None:
    """Link every module of the user. One Lucy cannot read is left out, with the reason."""
    catalog, installed, taken = read_json(CATALOG), read_json(INSTALLED), names_of_lucy()
    before = {module["id"] for module in catalog["modules"] if module.get("user")}
    catalog["modules"] = [module for module in catalog["modules"] if not module.get("user")]
    installed["modules"] = [module for module in installed["modules"] if module not in before]
    unlink_all()
    for folder in folders():
        try:
            if folder.name in taken:
                raise ValueError(f"{folder}: another module is already named {folder.name}")
            entry = catalog_entry(folder)
        except (ValueError, SystemExit) as error:
            place = f"{folder / 'module.toml'}: " if isinstance(error, tomllib.TOMLDecodeError) else ""
            print(f"Skipped a module. {place}{error}", file=sys.stderr)
            continue
        link(LUCY / entry["path"], folder)
        taken.add(folder.name)
        catalog["modules"].append(entry)
        installed["modules"].append(folder.name)
    write_json(CATALOG, catalog)
    write_json(INSTALLED, installed)
