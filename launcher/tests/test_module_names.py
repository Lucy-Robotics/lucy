import json

import pytest

from launcher import module_names
from launcher.constants import DEFAULT_CONFIG_FILE, REPO_ROOT
from launcher.package import Package


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    (tmp_path / "installer").mkdir()
    monkeypatch.setattr(module_names, "REPO_ROOT", tmp_path)
    module_names._names.cache_clear()
    yield tmp_path / "installer" / "modules.json"
    module_names._names.cache_clear()


def _robot(**fields):
    return Package({"id": "robot_arm", "type": "modifier", "requires_pkg": "arm_urdf", **fields}, [])


def test_a_robot_without_a_name_in_the_config_takes_the_one_of_its_module(catalog):
    catalog.write_text(json.dumps({"modules": [{"id": "arm_urdf", "name": "The Arm"}]}))
    assert _robot().name == "The Arm"


def test_a_name_in_a_local_config_wins(catalog):
    catalog.write_text(json.dumps({"modules": [{"id": "arm_urdf", "name": "The Arm"}]}))
    assert _robot(name="Mine").name == "Mine"


def test_without_a_catalog_a_robot_is_shown_by_its_package(catalog):
    assert _robot().name == "arm_urdf"


def test_the_launcher_config_names_no_robot_and_the_catalog_names_them_all():
    entries = [p for p in json.loads(DEFAULT_CONFIG_FILE.read_text())["packages"] if p["id"].startswith("robot_")]
    names = {m["id"]: m["name"] for m in json.loads((REPO_ROOT / "installer" / "modules.json").read_text())["modules"]}
    assert entries and all("name" not in p and names[p["requires_pkg"]] != p["requires_pkg"] for p in entries)
