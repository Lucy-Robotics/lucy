"""Each robot with a bridge declares exactly one bridge unit per board of its robot_definition.yaml."""

from pathlib import Path
import tomllib

import pytest
import yaml

ROBOTS = Path(__file__).resolve().parents[4] / "robots"
UNIT_PREFIX = "bridge_"


def bridge_units(robot: Path) -> dict:
    manifest = tomllib.loads((robot / "module.toml").read_text(encoding="utf-8"))
    units = manifest.get("units", {})
    return {
        key.removeprefix(UNIT_PREFIX).removesuffix("@"): spec
        for key, spec in units.items()
        if key.startswith(UNIT_PREFIX)
    }


def definition_boards(robot: Path) -> set[str]:
    path = robot / "config" / "robot_definition.yaml"
    return set(yaml.safe_load(path.read_text(encoding="utf-8")).get("boards") or {})


def has_bridge(robot: Path) -> bool:
    path = robot / "config" / "control.launch.yaml"
    return "bridge" in yaml.safe_load(path.read_text(encoding="utf-8"))


ROBOTS_WITH_BRIDGES = sorted(
    definition.parents[1]
    for definition in ROBOTS.glob("*/config/robot_definition.yaml")
    if has_bridge(definition.parents[1]) and definition_boards(definition.parents[1])
)


@pytest.mark.parametrize(
    "robot",
    sorted(manifest.parent for manifest in ROBOTS.glob("*/module.toml")),
    ids=lambda robot: robot.name,
)
def test_a_robot_without_a_bridge_declares_no_bridge_unit(robot):
    assert has_bridge(robot) or not bridge_units(robot)


@pytest.mark.parametrize("robot", ROBOTS_WITH_BRIDGES, ids=lambda robot: robot.name)
def test_one_bridge_unit_per_board_of_the_definition(robot):
    assert set(bridge_units(robot)) == definition_boards(robot)


@pytest.mark.parametrize("robot", ROBOTS_WITH_BRIDGES, ids=lambda robot: robot.name)
def test_each_unit_execs_its_own_board_with_its_own_shm_dir(robot):
    for board, spec in bridge_units(robot).items():
        assert spec["exec"][-3:] == ["%m", board, "%t/%i"]
        assert spec["env"]["LUCY_SHM_DIR"] == "%t/%i/shm"


@pytest.mark.parametrize("robot", ROBOTS_WITH_BRIDGES, ids=lambda robot: robot.name)
def test_each_unit_waits_for_the_run_folder_it_reads(robot):
    for spec in bridge_units(robot).values():
        assert "hardware.urdf@%i" in spec["after"]


@pytest.mark.parametrize("robot", ROBOTS_WITH_BRIDGES, ids=lambda robot: robot.name)
def test_the_robot_target_requires_every_bridge(robot):
    manifest = tomllib.loads((robot / "module.toml").read_text(encoding="utf-8"))
    units = manifest["units"]
    seen: set[str] = set()
    pending = ["robot@"]
    while pending:
        spec = units[pending.pop()]
        for reference in spec.get("requires", []):
            module, _, key = reference.partition(".")
            if module == robot.name:
                key = key.removesuffix("%i")
                if key not in seen:
                    seen.add(key)
                    pending.append(key)
    assert {f"{UNIT_PREFIX}{board}@" for board in bridge_units(robot)} <= seen
