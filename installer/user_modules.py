"""The modules the user wrote or added, which the catalog of Lucy does not hold.

They live in modules/ of the clone or of the install folder. .lucy/installed.json lists them beside the modules
of Lucy, so every program of Lucy finds them there and no file of Lucy changes.
"""

from __future__ import annotations

import json
import os
import sys
import tomllib
from pathlib import Path

import module_selection
import place
from host.unlinked_write import write_text_unlinked
from module_manifest import TYPES, api_routes, display_name, read_manifest

INSTALLED = place.ROOT / module_selection.INSTALLED


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def catalog_of_lucy() -> list[dict]:
    return read_json(place.ROOT / module_selection.CATALOG)["modules"]


def names_of_lucy() -> set[str]:
    return {module["id"] for module in catalog_of_lucy()}


def folders() -> list[Path]:
    of_lucy = {place.ROOT / module["path"] for module in catalog_of_lucy()}
    found = [manifest.parent for kind in TYPES for manifest in sorted(place.MODULES.glob(f"{kind}/*/module.toml"))]
    return [folder for folder in found if folder not in of_lucy]


def catalog_entry(folder: Path) -> dict:
    data = read_manifest(folder / "module.toml")
    module_type = TYPES[folder.parent.name]
    return {"id": folder.name, "name": display_name(str(folder), module_type, data.get("name"), folder.name),
            "description": data.get("summary", ""), "module_type": module_type,
            "requires": sorted({"core", *data.get("requires", [])}),
            "when": {condition: sorted(table.get("requires", [])) for condition, table in data.get("when", {}).items()},
            "packages": [], "pixi_feature": False,
            "api": api_routes(str(folder), data.get("api", {})),
            "path": folder.relative_to(place.MODULES.parent).as_posix(), "user": True}


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def link(path: Path, folder: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(folder), str(path))  # A symbolic link needs administrator rights.
    else:
        path.symlink_to(folder)


def link_all(of_lucy: set[str]) -> None:
    """The package reads its own folder: each module of the user is linked there.

    One Lucy cannot read too: lucyd stops the robot of a module whose folder is gone."""
    for path in (path for kind in TYPES for path in place.ROOT.glob(f"modules/{kind}/*")):
        if is_link(path):
            path.unlink()
    for folder in folders():
        if folder.name not in of_lucy:
            link(place.ROOT / folder.relative_to(place.MODULES.parent), folder)


def readable_entries(of_lucy: set[str], usable: set[str]) -> list[dict]:
    """One Lucy cannot read, or that needs a module out of `usable`, is left out with the reason."""
    entries, mine = {}, folders()
    names = {folder.name for folder in mine}
    for folder in mine:
        try:
            if folder.name in of_lucy or folder.name in entries:
                raise ValueError(f"{folder}: another module is already named {folder.name}")
            entry = catalog_entry(folder)
            missing = sorted(set(entry["requires"]) - usable - names or set(module_selection.needs(entry)) - of_lucy - names)
            if missing:
                raise ValueError(f"{folder}: this Lucy does not have {', '.join(missing)}, which it needs")
            entries[folder.name] = entry
        except (ValueError, TypeError, AttributeError, SystemExit) as error:  # A value of the wrong type raises the middle two.
            unnamed = isinstance(error, (tomllib.TOMLDecodeError, TypeError, AttributeError))
            where = f"{folder / 'module.toml'}: " if unnamed else ""
            print(f"Skipped a module. {where}{error}", file=sys.stderr)
    return list(entries.values())


def loaded_folders() -> list[Path]:
    installed = read_json(INSTALLED) if INSTALLED.is_file() else {}
    return [place.MODULES.parent / module["path"] for module in installed.get("user", [])]


def modules_before_an_install() -> list[str]:
    """Those the first install of a new clone picks, else every module."""
    catalog = module_selection.catalog(place.ROOT)
    if module_selection.is_new_clone(place.ROOT):
        return module_selection.resolve(module_selection.profile("default", catalog), catalog)
    return module_selection.module_ids(catalog)


def load() -> bool:
    """False when a module is left out."""
    of_lucy = names_of_lucy()
    installed = read_json(INSTALLED) if INSTALLED.is_file() else {"modules": modules_before_an_install()}
    before = {module["id"] for module in installed.get("user", [])}
    if place.IS_CLONE:
        modules = [module for module in installed["modules"] if module not in before]
    else:  # `lucy add` downloads some modules of the catalog: those installed have their manifest.
        modules = [m["id"] for m in catalog_of_lucy() if (place.ROOT / m["path"] / "module.toml").is_file()]
    # A clone installs what a module needs, the package only has what was downloaded.
    entries = readable_entries(of_lucy, of_lucy if place.IS_CLONE else set(modules))
    if not place.IS_CLONE:
        link_all(of_lucy)
    after = {**installed, "modules": [*modules, *(entry["id"] for entry in entries)], "user": entries}
    if after != installed:
        INSTALLED.parent.mkdir(parents=True, exist_ok=True)
        write_text_unlinked(INSTALLED, json.dumps(after, indent=2) + "\n")
    return len(entries) == len(folders())
