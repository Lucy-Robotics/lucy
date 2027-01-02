from __future__ import annotations

import json
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_selection  # noqa: E402
import place  # noqa: E402
from host.disk_space import EXTRACTED_PER_DOWNLOADED_BYTE, locked_packages, package_name, pixi_platform  # noqa: E402
from prebuilt import module_packages, panel_build  # noqa: E402
from prebuilt.write_workspace import is_for  # noqa: E402

FILE = "module_sizes.json"
EXTRACTION_RATIOS = Path(__file__).with_name("extraction_ratios.json")
SHOWN = ("backend", "robot", "addon")
TOOLS = "build"
BLOCK_BYTES = 4096
NAMED_SHARE_BYTES = 1_000_000


@dataclass(frozen=True)
class Package:
    download: int
    disk: int
    depends: list[str]


def on_disk(size: int) -> int:
    return -(-size // BLOCK_BYTES) * BLOCK_BYTES


def conda_name(url: str) -> str:
    return package_name(url).rsplit("-", 2)[0]


def packages_of_this_computer(lock: str, environment: str) -> dict[str, Package]:
    platform = pixi_platform()
    ratios = json.loads(EXTRACTION_RATIOS.read_text(encoding="utf-8")).get(platform, {})
    return {name: Package(size, int(size * ratios.get(name, EXTRACTED_PER_DOWNLOADED_BYTE)), depends)
            for url, (size, depends) in locked_packages(lock, platform, environment).items()
            for name in [conda_name(url)]}


def dependencies(table: dict) -> set[str]:
    targets = [content for target, content in table.get("target", {}).items() if is_for(target, {pixi_platform()})]
    return {name for part in (table, *targets) for name in part.get("dependencies", {})}


class Installation:
    def __init__(self, catalog: dict):
        self.catalog = catalog
        self.from_packages = place.uses_packages()
        folder, environment = (place.PACKAGES, "modules") if self.from_packages else (place.ROOT, "full")
        self.manifest = tomllib.loads((folder / "pixi.toml").read_text(encoding="utf-8"))
        self.packages = packages_of_this_computer((folder / "pixi.lock").read_text(encoding="utf-8"), environment)
        self.packaged = module_packages.packaged(module_packages.of_lucy(catalog))
        self.built = module_packages.built(module_packages.of_lucy(catalog))
        self.always = {TOOLS} if self.from_packages and self.compiles_changes() else set()

    def compiles_changes(self) -> bool:
        try:
            return bool(json.loads((place.ROOT / ".lucy" / "compiled.json").read_text(encoding="utf-8"))["files"])
        except OSError:
            return False

    def features(self, modules: list[str]) -> set[str]:
        if not self.from_packages:
            return set(module_selection.local_features(modules, self.catalog))
        offered = set(self.manifest["environments"]["modules"]["features"])
        compiles = any(m["id"] in modules and m["packages"] and m["id"] not in self.built
                       and m["module_type"] not in module_selection.FOLLOWERS for m in self.catalog["modules"])
        return (offered & set(modules)) | ({TOOLS} if compiles else set())

    def needed(self, modules: list[str], without: str = "") -> set[str]:
        features = (self.features(modules) | self.always) - {without}
        found, todo = set(), dependencies(self.manifest).union(
            *(dependencies(self.manifest.get("feature", {}).get(name, {})) for name in features))
        while todo:
            name = todo.pop()
            if name in self.packages and name not in found:
                found.add(name)
                todo.update(self.packages[name].depends)
        return found

    def disk(self, names: set[str]) -> int:
        return sum(self.packages[name].disk for name in names)

    def own_files(self, modules: set[str]) -> int:
        if not self.from_packages:
            return 0
        return sum(on_disk(path.stat().st_size)
                   for module in self.packaged if module["id"] in modules
                   for path in (place.ROOT / module["path"]).rglob("*") if path.is_file())


def size(module: str, installation: Installation) -> dict:
    catalog = installation.catalog
    picks = module_selection.picked(place.ROOT, catalog)
    resolve = module_selection.resolve
    others = [m for m in resolve([p for p in picks if p != module], catalog) if m != module]
    together = resolve([*picks, module], catalog)
    kept = installation.needed(others)
    added = installation.needed(together) - kept
    alone = added & installation.needed(together, without=TOOLS)
    shared = (installation.needed(resolve([module], catalog)) & kept) - installation.needed(resolve([], catalog))
    return {"download": sum(installation.packages[name].download for name in alone),
            "disk": installation.disk(alone) + installation.own_files(set(together) - set(others)),
            "tools": installation.disk(added - alone),
            "shared": installation.disk(shared),
            "shared_with": [m["id"] for m in catalog["modules"] if m["id"] in others and m["module_type"] in SHOWN
                            and installation.disk(installation.needed([m["id"]]) & shared) >= NAMED_SHARE_BYTES]}


def sizes(catalog: dict) -> dict[str, dict]:
    installation = Installation(catalog)
    return {m["id"]: size(m["id"], installation) for m in catalog["modules"]
            if m["module_type"] in SHOWN and not m.get("user")}


def main() -> None:
    panel = panel_build.folder() if place.uses_packages() else place.ROOT / "control_panel" / "public"
    (panel / FILE).write_text(json.dumps(sizes(module_selection.catalog(place.ROOT))), encoding="utf-8")


if __name__ == "__main__":
    main()
