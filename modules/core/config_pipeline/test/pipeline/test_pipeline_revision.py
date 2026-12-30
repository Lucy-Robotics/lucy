# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil

from lucy_config_generator.definition import generation_source
from lucy_config_generator.definition import META_KEY
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.ensure import STAMP_FILE
from lucy_config_generator.fitted_actuators import models_by_id
from lucy_config_generator.physical_limits import PHYSICAL_LIMIT_KEYS
from lucy_config_generator.root_blocks import set_root_block
from lucy_config_generator.root_blocks import strip_root_block
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_pipeline.core.pipeline.config_resolution import resolve_config
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_store.seeding import seed_config_dir
from lucy_config_store.store import ConfigStore
import pytest
import yaml

FIXTURES = Path(__file__).resolve().parents[3] / "config_generator/test/fixtures"
BOARD = "rp2040_left_arm"
LIMIT = {"a": "3.125", "b": "2.875"}
XACRO = "custom_ros2_control.xacro"
APPLIES = [{}, {"simulation_only": True}]
OFFLINE = [{"dry_run": True}, {"build_only": True}]


class Robot:
    def __init__(self, root: Path, serial: str = "SER"):
        self.root = root / "robot_urdf"
        urdf = self.root / "description" / "urdf" / "robot.urdf.xacro"
        urdf.parent.mkdir(parents=True)
        shutil.copy(FIXTURES / "test_robot.urdf.xacro", urdf)
        self.definition = self.root / "config" / "robot_definition.yaml"
        self.definition.parent.mkdir()
        self.mapping = yaml.safe_load((FIXTURES / "test_mapping.yaml").read_text())
        self.mapping["boards"][BOARD]["serial_id"] = serial
        self.mapping["generated_files"] = {"ros2_control_xacro": XACRO}
        self.write_definition(self.mapping)
        self.paths = PipelinePaths(
            config_dir=root / "hardware",
            urdf_xacro=urdf,
            base_path=self.root / "description",
            robot_root=self.root,
            workspace_src=root / "src",
        )
        self.store = ConfigStore(self.paths.config_dir)
        self.other_process = ConfigStore(self.paths.config_dir)
        self.seed()
        for name, limit in LIMIT.items():
            self.save(name, limit)
        self.store.activate("a")
        self.table = root / "src/firmware_stub/config" / f"config_{BOARD}.c"
        self.events: list[str] = []
        self.rendered: list[str] = []
        self.phases: list[str] = []

    def write_definition(self, mapping: dict) -> None:
        actuators = [
            {k: v for k, v in row.items() if k not in PHYSICAL_LIMIT_KEYS}
            for row in mapping["actuators"]
        ]
        self.definition.write_text(
            yaml.safe_dump({**mapping, "actuators": actuators}, sort_keys=False)
        )

    def seed(self) -> None:
        seed_config_dir(self.paths.config_dir, self.definition, self.root.name)

    def preset(self, limit: str) -> str:
        stamp = yaml.safe_load(
            seeded_text(self.root.name, self.definition.read_text())
        )["definition"]
        first, *others = self.mapping["actuators"]
        rows = [{**first, "limit_max": float(limit)}, *others]
        text = yaml.safe_dump({**self.mapping, "actuators": rows}, sort_keys=False)
        return set_root_block(text, "definition", stamp)

    def save(self, name: str, limit: str) -> None:
        self.store.write_named_yaml(name, self.preset(limit))

    @property
    def cache(self) -> Path:
        return self.paths.generated_dir

    def edit_active(self, edit) -> None:
        self.store.active_yaml.write_text(edit(self.store.active_yaml.read_text()))

    def run(self, mapping_file: str = "", **flags):
        return execute.run_pipeline(
            PipelineRequest(mapping_file=mapping_file, **flags),
            paths=self.paths,
            config_store=self.store,
            progress=lambda *, phase, **_kw: self.phases.append(phase),
            reload=lambda: self.events.append("reload") or (True, "ok"),
            wait_uptime=None,
            build_timeout_seconds=1,
            log_error=lambda _msg: None,
        )

    def build(self, **_options) -> list[str]:
        self.events.append(f"build {carried(self.table)}")
        return []

    def flash(self, *, before_write, on_confirmed, **_options) -> None:
        self.events.append("flash")
        before_write()
        on_confirmed(BOARD)


def carried(path: Path) -> str:
    # The dates in meta can contain the digits of a limit, such as 14:13:42.875.
    text = strip_root_block(path.read_text(encoding="utf-8"), META_KEY)
    return "".join(name for name, limit in LIMIT.items() if limit in text)


@pytest.fixture
def make_robot(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    render = render_phase.generate_to_dir

    def make(**options) -> Robot:
        robot = Robot(tmp_path, **options)

        def recording_render(paths, *, out_dir, targets, **kwargs):
            render(paths, out_dir=out_dir, targets=targets, **kwargs)
            firmware = targets == {"firmware"}
            name = f"config_{BOARD}.c" if firmware else XACRO
            robot.rendered.append(carried(out_dir / name))

        monkeypatch.setattr(render_phase, "generate_to_dir", recording_render)
        monkeypatch.setattr(execute, "run_build_phase", robot.build)
        monkeypatch.setattr(execute, "run_flash_phase", robot.flash)
        return robot

    return make


@pytest.fixture
def robot(make_robot) -> Robot:
    return make_robot()


def assert_refused(robot: Robot, mapping_file: str, flags: dict, reason: str) -> None:
    before = robot.store.active_yaml.read_bytes()
    result = robot.run(mapping_file, **flags)
    assert not result.success
    assert reason in result.message
    assert reason in result.errors[0]
    assert robot.events == robot.rendered == []
    assert not robot.cache.exists()
    assert not robot.table.exists()
    assert robot.store.active_yaml.read_bytes() == before


def assert_startup_reads(robot: Robot, name: str) -> None:
    xacro, stamp = robot.cache / XACRO, robot.cache / STAMP_FILE
    before = (stamp.read_text(), xacro.stat().st_mtime_ns)
    files = ensure_generated(robot.paths.config_dir, robot.root)
    assert (stamp.read_text(), xacro.stat().st_mtime_ns) == before
    assert carried(files.ros2_control_xacro) == carried(files.source_yaml) == name


@pytest.mark.parametrize("mapping_file", ["", "b"])
def test_after_activating_b_every_output_carries_b(robot, mapping_file):
    ensure_generated(robot.paths.config_dir, robot.root)
    assert carried(robot.cache / XACRO) == "a"
    robot.store.activate("b")
    result = robot.run(mapping_file)
    assert (result.success, result.config_name) == (True, "b"), result.errors
    assert robot.rendered == ["b", "b"]
    assert robot.events == ["build b", "flash", "reload"]
    assert robot.store.get_flashed_name() == "b"
    assert_startup_reads(robot, "b")


def test_simulation_caches_the_active_preset_for_the_next_start(robot):
    assert robot.run("a", simulation_only=True).success
    assert (robot.rendered, robot.events) == (["a"], ["reload"])
    assert_startup_reads(robot, "a")


@pytest.mark.parametrize("flags", APPLIES)
def test_applying_a_preset_that_is_not_active_writes_nothing(robot, flags):
    assert_refused(robot, "b", flags, "activate it again")


def test_host_without_serials_refuses_a_preset_that_is_not_active(make_robot):
    assert_refused(make_robot(serial=""), "b", {}, "activate it again")


@pytest.mark.parametrize("flags", APPLIES)
def test_same_name_with_another_content_is_refused(robot, flags):
    robot.save("a", LIMIT["b"])
    assert_refused(robot, "a", flags, "activate it again")


def test_same_content_under_another_name_is_refused(robot):
    robot.save("copy", LIMIT["a"])
    assert_refused(robot, "copy", {}, "activate it again")


def test_unknown_preset_is_named(robot):
    assert_refused(robot, "../a", {}, "no preset named '../a'")


def test_meta_only_change_is_accepted(robot):
    robot.store.record_flashed_preset("other")
    assert robot.run("a").success


def test_reordered_keys_are_accepted_and_the_active_order_is_rendered(robot):
    data = yaml.safe_load(robot.preset(LIMIT["a"]))
    data["boards"] = dict(reversed(data["boards"].items()))
    robot.store.write_named_yaml("a", yaml.safe_dump(data, sort_keys=False))
    assert robot.run("a", simulation_only=True).success
    xacro = (robot.cache / XACRO).read_text()
    assert xacro.index("left_a_joint") < xacro.index("right_a_joint")
    assert_startup_reads(robot, "a")


def test_path_with_the_active_content_reports_the_active_name(robot, tmp_path):
    path = tmp_path / "export.yaml"
    path.write_text("# exported\n" + robot.preset(LIMIT["a"]))
    result = robot.run(str(path))
    assert (result.success, result.config_name) == (True, "a")
    assert robot.store.get_flashed_name() == "a"


def test_path_with_another_content_is_refused(robot, tmp_path):
    path = tmp_path / "a.yaml"
    path.write_text(robot.preset(LIMIT["b"]))
    assert_refused(robot, str(path), {}, "activate its preset again")


@pytest.mark.parametrize("flags", APPLIES)
@pytest.mark.parametrize("mapping_file", ["", "a", "b"])
def test_outdated_definition_asks_for_a_service_restart(robot, flags, mapping_file):
    robot.write_definition({**robot.mapping, "robot_name": "next"})
    robot.store.activate("a")
    assert_refused(robot, mapping_file, flags, "restart the configuration service")
    robot.seed()
    assert robot.run("default", simulation_only=True).success


def test_active_file_without_a_definition_stamp_is_outdated(robot):
    robot.edit_active(lambda text: strip_root_block(text, "definition"))
    assert_refused(robot, "a", {}, "restart the configuration service")


def test_missing_active_file_is_not_replaced_by_the_definition(robot):
    robot.store.active_yaml.unlink()
    result = robot.run()
    assert not result.success
    assert "active.yaml" in result.message
    assert robot.events == robot.rendered == []


@pytest.mark.parametrize("flags", OFFLINE)
def test_offline_run_of_b_leaves_the_cache_on_active_a(robot, flags):
    ensure_generated(robot.paths.config_dir, robot.root)
    result = robot.run("b", **flags)
    assert (result.success, result.config_name) == (True, "b"), result.errors
    assert robot.rendered == ["b", "b"]
    assert robot.events == (["build b"] if "build_only" in flags else [])
    assert robot.store.get_active_name() == "a"
    assert_startup_reads(robot, "a")


def test_active_edited_after_the_resolution_does_not_reach_the_outputs(
    robot, monkeypatch
):
    validate = execute.validate_schema

    def edit_then_validate(text):
        robot.edit_active(lambda active: active.replace(LIMIT["a"], LIMIT["b"]))
        return validate(text)

    monkeypatch.setattr(execute, "validate_schema", edit_then_validate)
    result = robot.run()
    assert not result.success
    assert "the active configuration changed" in result.message
    assert robot.rendered == ["a", "a"]
    assert robot.events == ["build a", "flash"]
    assert carried(robot.cache / XACRO) == carried(robot.cache / "source.yaml") == "a"


def activate_during(robot, monkeypatch, step: str) -> list[str]:
    """Activate b from the service's store in this step, and collect the refusals."""
    original, refusals = getattr(execute, step), []

    def step_then_activate(*args, **kwargs):
        result = original(*args, **kwargs)
        try:
            robot.store.activate("b")
        except RuntimeError as refusal:
            refusals.append(str(refusal))
        return result

    monkeypatch.setattr(execute, step, step_then_activate)
    return refusals


@pytest.mark.parametrize(
    "step, flags",
    [("run_flash_phase", {}), ("render_outputs", {"simulation_only": True})],
)
def test_no_preset_is_activated_while_another_one_is_applied(
    robot, monkeypatch, step, flags
):
    refusals = activate_during(robot, monkeypatch, step)
    result = robot.run("a", **flags)
    assert (result.success, robot.store.get_active_name()) == (True, "a"), result.errors
    assert robot.events[-1] == "reload"
    assert ["being applied" in refusal for refusal in refusals] == [True]
    robot.store.activate("b")
    assert robot.store.get_active_name() == "b"


def test_a_failed_run_lets_the_next_preset_be_activated(robot, monkeypatch):
    def fail(**_options):
        raise RuntimeError("no board")

    monkeypatch.setattr(execute, "run_flash_phase", fail)
    assert not robot.run("a").success
    robot.store.activate("b")
    assert robot.store.get_active_name() == "b"


@pytest.mark.parametrize("flags", OFFLINE)
def test_a_preset_can_be_activated_during_an_offline_run(robot, monkeypatch, flags):
    refusals = activate_during(robot, monkeypatch, "render_outputs")
    assert robot.run("a", **flags).success
    assert (refusals, robot.store.get_active_name()) == ([], "b")


@pytest.mark.parametrize("mapping_file", ["", "a"])
def test_another_preset_activated_during_the_flash_is_not_loaded(
    robot, monkeypatch, mapping_file
):
    def flash_then_activate(**options):
        robot.flash(**options)
        robot.other_process.activate("b")

    monkeypatch.setattr(execute, "run_flash_phase", flash_then_activate)
    result = robot.run(mapping_file)
    assert robot.events == ["build a", "flash"]
    assert not result.success
    assert f"flash done for {BOARD}" in result.message
    assert "the active configuration changed" in result.errors[0]


@pytest.mark.parametrize("flags", APPLIES)
def test_a_refused_reload_is_reported_in_the_reload_phase(robot, monkeypatch, flags):
    render = execute.render_outputs

    def render_then_activate(*args, **kwargs):
        render(*args, **kwargs)
        robot.other_process.activate("b")

    monkeypatch.setattr(execute, "render_outputs", render_then_activate)
    result = robot.run("a", **flags)
    assert "the active configuration changed" in result.message
    assert "reload" not in robot.events
    assert robot.phases[-1] == "reload"


def test_the_applied_preset_activated_again_during_the_flash_is_loaded(
    robot, monkeypatch
):
    def flash_then_activate(**options):
        robot.flash(**options)
        robot.other_process.activate("a")

    monkeypatch.setattr(execute, "run_flash_phase", flash_then_activate)
    assert robot.run("a").success
    assert robot.events[-1] == "reload"


def test_offline_run_without_a_definition_uses_the_models_of_the_default_preset(robot):
    for name, model in (("default", "maker/current"), ("a", "maker/old")):
        preset = yaml.safe_load(robot.preset(LIMIT["a"]))
        for row in preset["actuators"]:
            row["model"] = model
        robot.store.write_named_yaml(name, yaml.safe_dump(preset, sort_keys=False))
    robot.store.activate("a")
    robot.definition.unlink()

    def models(**flags) -> set[str]:
        request = PipelineRequest(**flags)
        config = resolve_config(request, robot.store, robot.root)
        return set(models_by_id(config.text).values())

    assert models(dry_run=True) == models(build_only=True) == {"maker/current"}
    startup = generation_source(robot.paths.config_dir, robot.root, robot.root.name)
    assert models() == set(models_by_id(startup).values())


def test_package_without_a_definition_compares_presets_with_the_same_models(robot):
    default = yaml.safe_load(robot.preset(LIMIT["a"]))
    robot.definition.unlink()
    for row in default["actuators"]:
        row["model"] = "maker/one"
    robot.store.write_named_yaml("default", yaml.safe_dump(default, sort_keys=False))
    assert robot.run("a", simulation_only=True).success
    assert_startup_reads(robot, "a")
