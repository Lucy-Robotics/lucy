import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for folder in (ROOT, ROOT / "installer"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import install  # noqa: E402
import pixi_colcon_build  # noqa: E402


@pytest.mark.skipif(sys.platform != "win32", reason="runs a batch file through cmd")
def test_vcvars_runs_from_program_files_x86(tmp_path, monkeypatch):
    folder = tmp_path / "Program Files (x86)" / "Build"
    folder.mkdir(parents=True)
    (folder / "cl.exe").touch()
    vcvars = folder / "vcvars64.bat"
    vcvars.write_text('@echo off\nset "PATH=%~dp0;%PATH%"\nset "Lucy_Marker=yes"\n')
    monkeypatch.setattr(install, "find_vcvars", lambda: vcvars)

    env = install.msvc_environment()

    assert env["LUCY_MARKER"] == "yes"
    assert env["PATH"].startswith(str(folder))


def _vcvars_result(monkeypatch, returncode, stdout, stderr=""):
    monkeypatch.setattr(install, "find_vcvars", lambda: Path("vcvars64.bat"))
    monkeypatch.setattr(
        install, "run_quiet", lambda cmd, timeout: subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
    )


@pytest.mark.parametrize("returncode", [0, 1])
def test_vcvars_without_cl_reports_what_it_printed(monkeypatch, returncode):
    _vcvars_result(monkeypatch, returncode, "[ERROR] no toolset\nPath=nowhere\n", "broken install")

    with pytest.raises(RuntimeError) as error:
        install.msvc_environment()

    assert "no toolset" in str(error.value) and "broken install" in str(error.value)
    assert "Path=" not in str(error.value)


def _broken_vcvars():
    raise RuntimeError("vcvars64.bat did not provide cl.exe")


@pytest.mark.parametrize("cl", [None, "C:/VS/cl.exe"])
def test_build_stops_on_broken_vcvars_unless_cl_is_on_path(monkeypatch, cl):
    monkeypatch.setattr(pixi_colcon_build, "msvc_environment", _broken_vcvars)
    monkeypatch.setattr(pixi_colcon_build.shutil, "which", lambda name: cl)
    monkeypatch.setattr(pixi_colcon_build.sys, "platform", "win32")

    if cl:
        assert pixi_colcon_build.build_env() == dict(os.environ)
    else:
        with pytest.raises(SystemExit, match="did not provide cl.exe"):
            pixi_colcon_build.build_env()
