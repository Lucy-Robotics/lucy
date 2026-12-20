from pathlib import Path

from lucy_config_pipeline.core.pipeline import build as pipeline_build
import pytest


def _sample_data() -> dict:
    return {
        "firmware": {"source_dir": "fw", "build_dir": "build"},
        "boards": {"rp2040_right_arm": {"firmware_target": "pico_micro_ros_right_arm"}},
    }


def test_run_build_phase_requires_source_dir(tmp_path: Path):
    feedback_calls: list[dict] = []
    with pytest.raises(FileNotFoundError):
        pipeline_build.run_build_phase(
            data=_sample_data(),
            selected_boards=None,
            workspace_src=tmp_path,
            timeout_seconds=10,
            feedback=lambda **kwargs: feedback_calls.append(kwargs),
            log_error=lambda _msg: None,
        )


def test_run_build_phase_reports_missing_uf2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    fw_src = tmp_path / "fw"
    fw_src.mkdir(parents=True)
    errors: list[str] = []

    def fake_run_command(**_kwargs):
        return None

    monkeypatch.setattr(pipeline_build, "_run_command", fake_run_command)

    failed = pipeline_build.run_build_phase(
        data=_sample_data(),
        selected_boards=None,
        workspace_src=tmp_path,
        timeout_seconds=10,
        feedback=lambda **_kwargs: None,
        log_error=lambda msg: errors.append(msg),
    )

    assert failed == ["rp2040_right_arm"]
    assert errors


def test_run_build_phase_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fw_src = tmp_path / "fw"
    fw_build = fw_src / "build"
    fw_build.mkdir(parents=True)
    (fw_build / "CMakeCache.txt").write_text("cached", encoding="utf-8")

    def fake_run_command(*, cmd: list[str], cwd: Path, **_kwargs):
        if cmd[0] == "make":
            (cwd / "pico_micro_ros_right_arm.uf2").write_text("ok", encoding="utf-8")

    monkeypatch.setattr(pipeline_build, "_run_command", fake_run_command)

    failed = pipeline_build.run_build_phase(
        data=_sample_data(),
        selected_boards=None,
        workspace_src=tmp_path,
        timeout_seconds=10,
        feedback=lambda **_kwargs: None,
        log_error=lambda _msg: None,
    )

    assert failed == []


def test_mega_board_builds_with_cargo_and_its_generated_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    crate = tmp_path / "fw" / "firmwares" / "arduino_mega"
    artifacts = crate / "target" / "lucy"
    artifacts.mkdir(parents=True)
    (artifacts / "config_mega_left.rs").write_text("// tables", encoding="utf-8")
    calls: list[dict] = []

    def fake_run_command(*, cmd: list[str], cwd: Path, env=None, **_kwargs):
        calls.append({"cmd": cmd, "cwd": cwd, "env": env})
        elf = cwd / pipeline_build.MEGA_ELF
        elf.parent.mkdir(parents=True, exist_ok=True)
        elf.write_bytes(b"elf")

    monkeypatch.setattr(pipeline_build, "_run_command", fake_run_command)
    failed = pipeline_build.run_build_phase(
        data={
            "firmware": {"source_dir": "fw", "build_dir": "build"},
            "boards": {
                "mega_left": {
                    "board_class": "i2c_pwm_only",
                    "firmware_target": "arduino_mega",
                },
            },
        },
        selected_boards=None,
        workspace_src=tmp_path,
        timeout_seconds=10,
        feedback=lambda **_kwargs: None,
        log_error=lambda _msg: None,
    )

    assert failed == []
    assert [c["cmd"] for c in calls] == [["cargo", "build", "--release"]]
    assert calls[0]["cwd"] == crate
    assert calls[0]["env"]["LUCY_MEGA_BOARD_CONFIG"] == str(
        artifacts / "config_mega_left.rs"
    )
    assert (artifacts / "mega_left.elf").read_bytes() == b"elf"


SERVO2040_DATA = {
    "firmware": {"source_dir": "fw", "build_dir": "build"},
    "boards": {
        "rp2040_torso_head": {
            "firmware_target": "pico_micro_ros_torso",
            "serial_id": "TORSO123",
            "buses": [{"id": "internal", "kind": "internal_pwm", "channels": 18}],
        },
    },
}


def _servo2040_crate(tmp_path: Path) -> tuple[Path, Path]:
    crate = tmp_path / "fw" / "firmwares" / "rp2040"
    artifacts = crate / "target" / "lucy"
    artifacts.mkdir(parents=True)
    (artifacts / "config_rp2040_torso_head.rs").write_text("// tables", "utf-8")
    return crate, artifacts


def _fake_cargo(commands: list, envs: list):
    def fake_run_command(*, cmd: list[str], cwd: Path, env=None, **_kwargs):
        commands.append({"cmd": cmd, "cwd": cwd})
        envs.append(env)
        elf = cwd / "target" / pipeline_build.SERVO2040_ELF
        elf.parent.mkdir(parents=True, exist_ok=True)
        elf.write_bytes(b"elf")

    return fake_run_command


def _build(tmp_path: Path, data: dict, errors: list | None = None) -> list[str]:
    return pipeline_build.run_build_phase(
        data=data,
        selected_boards=None,
        workspace_src=tmp_path,
        timeout_seconds=10,
        feedback=lambda **_kwargs: None,
        log_error=(errors.append if errors is not None else lambda _msg: None),
    )


def test_servo2040_board_builds_with_cargo_its_tables_and_serial_into_a_uf2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    crate, artifacts = _servo2040_crate(tmp_path)
    commands: list = []
    envs: list = []
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    monkeypatch.setattr(pipeline_build, "_run_command", _fake_cargo(commands, envs))
    monkeypatch.setattr(pipeline_build, "elf_to_uf2", lambda elf: b"uf2:" + elf)

    failed = _build(tmp_path, SERVO2040_DATA)

    assert failed == []
    assert [c["cmd"] for c in commands] == [pipeline_build.SERVO2040_BUILD]
    assert commands[0]["cwd"] == crate
    assert envs[0]["LUCY_SERVO2040_BOARD_CONFIG"] == str(
        artifacts / "config_rp2040_torso_head.rs"
    )
    assert envs[0]["DEVICE_SERIAL_NUMBER"] == "TORSO123"
    uf2 = tmp_path / "fw" / "build" / "pico_micro_ros_torso.uf2"
    assert uf2.read_bytes() == b"uf2:elf"


def test_servo2040_board_does_not_run_cmake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _servo2040_crate(tmp_path)
    commands: list = []
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    monkeypatch.setattr(pipeline_build, "_run_command", _fake_cargo(commands, []))
    monkeypatch.setattr(pipeline_build, "elf_to_uf2", lambda elf: elf)
    _build(tmp_path, SERVO2040_DATA)
    assert not any(c["cmd"][0] in ("cmake", "make") for c in commands)


def test_servo2040_board_without_serial_gets_no_usb_serial_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _servo2040_crate(tmp_path)
    envs: list = []
    board = {**SERVO2040_DATA["boards"]["rp2040_torso_head"], "serial_id": ""}
    data = {
        "firmware": SERVO2040_DATA["firmware"],
        "boards": {"rp2040_torso_head": board},
    }
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    monkeypatch.setenv("DEVICE_SERIAL_NUMBER", "left-over")
    monkeypatch.setattr(pipeline_build, "_run_command", _fake_cargo([], envs))
    monkeypatch.setattr(pipeline_build, "elf_to_uf2", lambda elf: elf)
    _build(tmp_path, data)
    assert "DEVICE_SERIAL_NUMBER" not in envs[0]


def test_servo2040_board_without_generated_tables_is_reported_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    (tmp_path / "fw").mkdir()
    errors: list[str] = []
    monkeypatch.setattr(pipeline_build, "_run_command", lambda **_kwargs: None)
    failed = _build(tmp_path, SERVO2040_DATA, errors)
    assert failed == ["rp2040_torso_head"]
    assert "missing generated board config" in errors[0]
