import re
import tomllib
from pathlib import Path

import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())
PLATFORM = "linux-64"


def locked_packages():
    """{name: names it depends on} of the environment that holds every module."""
    lock = yaml.load((ROOT / "pixi.lock").read_text(encoding="utf-8"), getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    records = {record["conda"]: record for record in lock["packages"] if "conda" in record}
    urls = [p["conda"] for p in lock["environments"]["full"]["packages"][PLATFORM] if "conda" in p]
    return {url.rsplit("/", 1)[1].rsplit("-", 2)[0]: [d.split()[0] for d in records[url].get("depends", [])] for url in urls}


def brought_by(names, locked):
    found, waiting = set(), list(names)
    while waiting:
        name = waiting.pop()
        if name in locked and name not in found:
            found.add(name)
            waiting += locked[name]
    return found


def test_core_installs_the_ros_packages_it_needs_without_any_addon():
    pixi = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    locked = locked_packages()
    brought = brought_by([*pixi["dependencies"], *pixi["feature"]["core"]["dependencies"]], locked)
    needed = set()
    for package_xml in (ROOT / "modules" / "core").rglob("package.xml"):
        names = re.findall(r"<(?:\w+_)?depend>\s*([^<\s]+)", package_xml.read_text(encoding="utf-8"))
        needed |= {f"ros2-{name.replace('_', '-')}" for name in names}
    assert "ros2-sensor-msgs" in needed & brought
    assert sorted((needed & set(locked)) - brought) == []
