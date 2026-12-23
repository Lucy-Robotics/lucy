"""Each robot module declares exactly one bridge unit per board of its robot_definition.yaml."""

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


def extended_robot(robot: Path) -> Path:
    override = robot / "config" / "robot_override.yaml"
    if not override.is_file():
        return robot
    return robot.parent / yaml.safe_load(override.read_text(encoding="utf-8"))["extends"]


def definition_boards(robot: Path) -> set[str]:
    path = extended_robot(robot) / "config" / "robot_definition.yaml"
    return set(yaml.safe_load(path.read_text(encoding="utf-8")).get("boards") or {})


ROBOTS_WITH_UNITS = sorted(
    robot for robot in ROBOTS.iterdir() if (robot / "module.toml").is_file() and bridge_units(robot)
)


def test_the_robots_with_bridge_units_are_found():
    assert {robot.name for robot in ROBOTS_WITH_UNITS} >= {"so_arm101_urdf", "inmoov_urdf"}


@pytest.mark.parametrize("robot", ROBOTS_WITH_UNITS, ids=lambda robot: robot.name)
def test_one_bridge_unit_per_board_of_the_definition(robot):
    assert set(bridge_units(robot)) == definition_boards(robot)


@pytest.mark.parametrize("robot", ROBOTS_WITH_UNITS, ids=lambda robot: robot.name)
def test_each_unit_execs_its_own_board_with_its_own_shm_dir(robot):
    for board, spec in bridge_units(robot).items():
        assert spec["exec"][-2:] == ["%m", board]
        assert spec["env"]["LUCY_SHM_DIR"] == "%t/%i/shm"


@pytest.mark.parametrize("robot", ROBOTS_WITH_UNITS, ids=lambda robot: robot.name)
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


@pytest.mark.parametrize("robot", ROBOTS_WITH_UNITS, ids=lambda robot: robot.name)
def test_a_variant_cannot_run_beside_the_robot_it_extends(robot):
    def claims(package: Path) -> dict:
        return {board: spec["resources"]["exclusive"] for board, spec in bridge_units(package).items()}

    assert claims(robot) == claims(extended_robot(robot))
