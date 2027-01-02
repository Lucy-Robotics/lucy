# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import time

from lucy_config_generator.publish import publish
from lucy_config_generator.publish import STAMP_FILE
from lucy_config_generator.robot_paths import STOCK_LIMITS_REL
from lucy_config_generator.testing.robot_package import folder_state
import pytest

OUTPUTS = ("one.txt", "two.txt")


@pytest.fixture
def package(tmp_path: Path) -> Path:
    stock = tmp_path / "pkg" / STOCK_LIMITS_REL
    stock.parent.mkdir(parents=True)
    stock.write_text("joints:\n  Jaw: [-1.0, 1.0]\n", encoding="utf-8")
    return tmp_path / "pkg"


@pytest.fixture
def renders() -> list[list[str]]:
    return []


@pytest.fixture
def run(package, renders, tmp_path):
    def render(source, output_dir, xacro_args):
        renders.append(list(xacro_args))
        time.sleep(0.05)
        for name in OUTPUTS:
            (output_dir / name).write_text(source.read_text(encoding="utf-8"))

    def run(source_text="robot: one\n"):
        return publish(
            tmp_path / "out",
            source_text=source_text,
            package_root=package,
            outputs=OUTPUTS,
            render=render,
        )

    return run


def test_the_render_gets_the_joint_limits_that_are_published(run, renders):
    published = run()
    assert published.joint_limits == published.folder / "joint_limits.yaml"
    assert published.joint_limits.is_file()
    assert renders == [[f"joint_limits_file:={published.joint_limits.as_posix()}"]]


def test_a_warm_cache_is_not_rendered_again(run, renders):
    folder = run().folder
    before = folder_state(folder)
    assert run().folder == folder
    assert len(renders) == 1
    assert folder_state(folder) == before


def test_any_deleted_file_is_generated_again(run, renders):
    folder = run().folder
    names = {path.name for path in folder.iterdir()} - {".lock"}
    assert names == {*OUTPUTS, "joint_limits.yaml", "source.yaml", STAMP_FILE}
    for count, name in enumerate(sorted(names), start=2):
        (folder / name).unlink()
        run()
        assert (folder / name).is_file()
        assert len(renders) == count


def test_an_interrupted_render_is_not_taken_for_valid(run, renders, monkeypatch):
    folder = run().folder
    replace, moved = os.replace, []

    def interrupted(source, target):
        if ".gen." in str(source):
            moved.append(target)
            if len(moved) == 2:
                raise KeyboardInterrupt
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            run("robot: two\n")
    assert not (folder / STAMP_FILE).exists()
    assert not list(folder.glob(".gen.*"))
    run()
    assert len(renders) == 3
    for name in OUTPUTS:
        assert (folder / name).read_text(encoding="utf-8") == "robot: one\n"


@pytest.mark.parametrize("warm", [True, False])
def test_the_folder_of_a_killed_render_is_removed(run, warm):
    folder = run().folder
    killed = folder / ".gen.killed"
    killed.mkdir()
    (killed / "one.txt").touch()
    run("robot: one\n" if warm else "robot: two\n")
    assert not killed.exists()


def test_concurrent_callers_render_once(run, renders):
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: run(), range(4)))
    assert len(renders) == 1


def test_a_meta_change_refreshes_the_source_without_rendering(run, renders):
    run("meta: {name: one}\nrobot: one\n")
    published = run("meta: {name: two}\nrobot: one\n")
    assert len(renders) == 1
    assert "name: two" in published.source_yaml.read_text(encoding="utf-8")
