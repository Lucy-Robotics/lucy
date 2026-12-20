import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location("ci_colcon_test", ROOT / "ci_colcon_test.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_failure_dump_asks_colcon_for_verbose_results_with_options_it_accepts(monkeypatch, tmp_path):
    module = _module()
    calls = []
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    module.dump_failure_logs()
    assert calls == [["colcon", "test-result", "--verbose"]]


def test_failure_dump_prints_the_failing_test_log(monkeypatch, tmp_path, capsys):
    module = _module()
    log = tmp_path / "log" / "test_1" / "pkg" / "stdout.log"
    log.parent.mkdir(parents=True)
    log.write_text("1: FAILED test/test_x.py::test_y - AssertionError\n")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0))
    module.dump_failure_logs()
    assert "test_x.py::test_y - AssertionError" in capsys.readouterr().out


def test_ros_coverage_script_covers_every_package_that_has_python_tests():
    script = (ROOT / "ci_ros_coverage.sh").read_text()
    repo = ROOT.parents[1]
    tested = {
        test_dir.parent.relative_to(repo).as_posix()
        for pattern in ("modules/core/*/test", "modules/addons/*/ros/test", "modules/robots/*/test")
        for test_dir in repo.glob(pattern)
        if any(test_dir.glob("test_*.py"))
    }
    assert tested
    for package_dir in tested:
        assert f" {package_dir} " in script or f" {package_dir}\"" in script, package_dir


def test_colcon_only_selects_the_named_packages_instead_of_skipping():
    module = _module()
    selection = module.package_selection({"CI_COLCON_ONLY": "lucy_control_supervisor camera_ros"})
    assert selection == ["--packages-select", "lucy_control_supervisor", "camera_ros"]


def test_without_colcon_only_the_base_skip_list_is_skipped():
    module = _module()
    selection = module.package_selection({})
    assert selection == ["--packages-skip", *module.BASE_SKIP]


def test_every_pytest_the_colcon_run_starts_loads_the_skip_guard():
    module = _module()
    environ = {"PYTHONPATH": "/existing", "PYTEST_ADDOPTS": "-q"}
    module.guard_environment(environ)
    assert environ["PYTEST_ADDOPTS"] == "-p ci_skip_guard -q"
    assert environ["PYTHONPATH"].split(module.os.pathsep) == [str(ROOT), "/existing"]


def test_packages_whose_pytest_ini_asks_for_coverage_get_the_coverage_plugin_loaded():
    module = _module()
    environ = {"CI_COLCON_ONLY": "camera_ros"}
    module.guard_environment(environ)
    assert environ["PYTEST_ADDOPTS"] == "-p ci_skip_guard -p pytest_cov"


def test_the_skip_guard_is_importable_from_the_path_the_colcon_run_sets():
    assert (ROOT / "ci_skip_guard.py").is_file()


def _colcon_wrapper_run(tmp_path, extra_env):
    fake = tmp_path / "colcon"
    fake.write_text('#!/bin/sh\necho "ADDOPTS=$PYTEST_ADDOPTS"\necho "ARGS=$*"\n')
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", **extra_env}
    env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(
        ["bash", str(ROOT / "ci_colcon_test.sh")], env=env, text=True, capture_output=True, check=True
    )
    return result.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="the wrapper is a bash script (not on Windows)")
def test_colcon_wrapper_loads_the_skip_guard_and_coverage_plugin_for_selected_packages(tmp_path):
    out = _colcon_wrapper_run(tmp_path, {"CI_COLCON_ONLY": "camera_ros"})
    assert "ADDOPTS=-p pytest_cov -p ci_skip_guard" in out
    assert "--packages-select camera_ros" in out


@pytest.mark.skipif(sys.platform == "win32", reason="the wrapper is a bash script (not on Windows)")
def test_colcon_wrapper_skips_the_base_packages_without_selection(tmp_path):
    out = _colcon_wrapper_run(tmp_path, {"CI_COLCON_ONLY": ""})
    assert "ADDOPTS=-p ci_skip_guard" in out
    assert "pytest_cov" not in out
    assert "--packages-skip lucy_cli lucy_config_pipeline lucy_control_supervisor camera_ros" in out
