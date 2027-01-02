# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import time

from lucy_config_generator.definition import seeded_text
from lucy_config_pipeline.core.pipeline.backend_stack import run_backend_stack
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineAbort
from lucy_config_pipeline.core.pipeline.request import PipelineCancelled
import pytest
import yaml

SO_ARM101 = Path(__file__).resolve().parents[4] / "robots" / "so_arm101_urdf"
RECORD = """
import json, os, pathlib, sys
seen = {"argv": sys.argv[1:], "config": pathlib.Path(sys.argv[4]).read_text()}
seen |= {k: os.environ.get(k) for k in ("LUCY_CONFIG_DIR", "LUCY_CACHE_DIR")}
pathlib.Path(os.environ["RECORD"]).write_text(json.dumps(seen))
"""


@pytest.fixture
def paths(tmp_path) -> PipelinePaths:
    return PipelinePaths(
        config_dir=tmp_path / "hardware",
        urdf_xacro=SO_ARM101 / "description" / "urdf" / "robot.urdf.xacro",
        base_path=SO_ARM101 / "description",
        robot_root=SO_ARM101,
        workspace_src=tmp_path / "src",
    )


@pytest.fixture
def mujoco(tmp_path, monkeypatch):
    def install(code: str) -> None:
        package = tmp_path / "site" / "lucy_mujoco"
        package.mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "stack.py").write_text(code, encoding="utf-8")
        monkeypatch.syspath_prepend(str(package.parent))
        monkeypatch.setenv("PYTHONPATH", str(package.parent), prepend=os.pathsep)

    return install


@pytest.fixture
def run(paths, tmp_path):
    def run(backend="mujoco", text="x: 1\n", updates_cache=True, **options):
        run_backend_stack(
            backend,
            paths,
            config_yaml=text,
            work_dir=tmp_path / "work",
            updates_cache=updates_cache,
            **options,
        )

    return run


@pytest.mark.parametrize("updates_cache", [True, False])
def test_the_command_of_any_backend_gets_the_given_text(
    run, mujoco, paths, tmp_path, monkeypatch, updates_cache
):
    mujoco(RECORD)
    monkeypatch.setenv("RECORD", str(tmp_path / "seen.json"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    run(text="# mine\nx: 1\n", updates_cache=updates_cache)
    seen = json.loads((tmp_path / "seen.json").read_text(encoding="utf-8"))
    work = tmp_path / "work"
    config = str(work / "config.yaml")
    assert seen["argv"] == [str(SO_ARM101), str(work / "run"), "--config", config]
    assert seen["config"] == "# mine\nx: 1\n"
    assert seen["LUCY_CONFIG_DIR"] == str(paths.config_dir)
    cache = tmp_path / "cache" if updates_cache else work / "cache"
    assert seen["LUCY_CACHE_DIR"] == str(cache)


def test_a_run_apart_from_the_cache_keeps_the_downloaded_meshes(
    paths, mujoco, tmp_path, monkeypatch
):
    robot = tmp_path / "robot"
    (robot / "config").mkdir(parents=True)
    url = (tmp_path / "offline.tar").as_uri()
    manifest = {"url": url, "sha256": "a" * 64, "size": 1}
    (robot / "config" / "sim_meshes.yaml").write_text(yaml.safe_dump(manifest))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    meshes = tmp_path / "cache" / "meshes" / "robot" / ("a" * 16)
    meshes.mkdir(parents=True)
    monkeypatch.setenv("RECORD", str(tmp_path / "seen"))
    mujoco(
        "import os, pathlib, sys\n"
        "from lucy_config_generator.sim_meshes import ensure_sim_meshes\n"
        "robot = pathlib.Path(sys.argv[1])\n"
        "found = ensure_sim_meshes(robot.name, robot)\n"
        "pathlib.Path(os.environ['RECORD']).write_text(str(found))\n"
    )
    run_backend_stack(
        "mujoco",
        replace(paths, robot_root=robot),
        config_yaml="x: 1\n",
        work_dir=tmp_path / "work",
        updates_cache=False,
    )
    assert (tmp_path / "seen").read_text(encoding="utf-8") == str(meshes)


def test_a_failure_shows_the_error_of_the_command(run, mujoco):
    mujoco(
        "import sys; sys.exit('a warning\\nerror: bad joints\\n  board b1: serial x')"
    )
    with pytest.raises(PipelineAbort) as abort:
        run()
    assert abort.value.message == (
        "the mujoco backend cannot generate its files: bad joints"
    )
    messages = [json.loads(line)["message"] for line in abort.value.errors]
    assert messages == ["bad joints", "serial x"]


def test_a_crash_shows_its_last_line(run, mujoco):
    mujoco("raise KeyError('boom')")
    with pytest.raises(PipelineAbort, match="files: KeyError: 'boom'"):
        run()


def test_a_silent_failure_gives_the_exit_code(run, mujoco):
    mujoco("raise SystemExit(3)")
    with pytest.raises(PipelineAbort, match="lucy_mujoco.stack exited with code 3"):
        run()


def test_a_backend_that_is_not_installed_is_named(run):
    with pytest.raises(PipelineAbort, match="lucy_absent is not installed") as abort:
        run("absent")
    assert len(abort.value.errors) == 1


def test_a_command_that_hangs_is_stopped(run, mujoco):
    mujoco("import time; time.sleep(60)")
    start = time.monotonic()
    with pytest.raises(PipelineAbort, match="no answer after 0.3s"):
        run(timeout_seconds=0.3)
    assert time.monotonic() - start < 30


def test_a_cancel_stops_the_command(run, mujoco):
    mujoco("import time; time.sleep(60)")
    start = time.monotonic()
    with pytest.raises(PipelineCancelled, match="cancelled during generate"):
        run(cancelled=lambda: True)
    assert time.monotonic() - start < 30


@pytest.mark.parametrize("reason", ["timeout", "cancel"])
def test_a_stopped_command_takes_its_children_along(
    run, mujoco, tmp_path, monkeypatch, reason
):
    beats = tmp_path / "beats"
    monkeypatch.setenv("BEATS", str(beats))
    mujoco(
        "import subprocess, sys, time\n"
        "child = '''import os, time\n"
        "for _ in range(600):\n"
        "    with open(os.environ['BEATS'], 'a') as beats:\n"
        "        beats.write('.')\n"
        "    time.sleep(0.05)'''\n"
        "subprocess.Popen([sys.executable, '-c', child])\n"
        "time.sleep(60)\n"
    )
    if reason == "timeout":
        with pytest.raises(PipelineAbort, match="no answer after 3s"):
            run(timeout_seconds=3)
    else:
        with pytest.raises(PipelineCancelled):
            run(cancelled=beats.exists)
    beaten = beats.stat().st_size
    time.sleep(0.5)
    assert beats.stat().st_size == beaten


def _calibrated() -> str:
    definition = SO_ARM101 / "config" / "robot_definition.yaml"
    text = seeded_text(SO_ARM101.name, definition.read_text(encoding="utf-8"))
    data = yaml.safe_load(text)
    data["calibration"] = {"homing_offsets": {}}
    for row in data["actuators"]:
        row.update(offset=0.0, limit_min=-0.1, limit_max=0.1, default=0.0)
    return yaml.safe_dump(data, sort_keys=False)


@pytest.mark.parametrize(
    "backend, code, message",
    [
        (
            "hardware",
            "from lucy_hardware import stack, limits\n"
            "limits.urdf_limits_from_config = lambda config: {\n"
            "    row['urdf_joint']: (-9.0, 9.0) for row in config['actuators']}\n",
            "generated limits do not match the calibration",
        ),
        (
            "gazebo",
            "from lucy_gazebo import stack, generated\n"
            "def broken(*_args):\n"
            "    raise ValueError('broken template')\n"
            "generated.render_gazebo_xacro = broken\n",
            "broken template",
        ),
    ],
)
def test_what_a_real_backend_refuses_stops_the_run(
    run, mujoco, tmp_path, monkeypatch, backend, code, message
):
    pytest.importorskip(f"lucy_{backend}")
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    mujoco(f"import sys\n{code}sys.exit(stack.main(sys.argv[1:]))\n")
    with pytest.raises(PipelineAbort, match=message):
        run(text=_calibrated())
    assert not (tmp_path / "work" / "run").exists()


@pytest.mark.parametrize("backend", ["emulator", "gazebo", "hardware"])
def test_a_real_backend_accepts_a_calibrated_robot(run, tmp_path, monkeypatch, backend):
    pytest.importorskip(f"lucy_{backend}")
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    run(backend, text=_calibrated())
    assert (tmp_path / "work" / "run" / "robot.urdf").is_file()
