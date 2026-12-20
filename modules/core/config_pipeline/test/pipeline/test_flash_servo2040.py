from pathlib import Path

from lucy_config_pipeline.core import boards_detect
from lucy_config_pipeline.core.pipeline import flash as pipeline_flash
import pytest

SERIAL = "lucyrp2040torsohead"


def _data() -> dict:
    return {
        "firmware": {"source_dir": "fw", "build_dir": "build"},
        "boards": {
            "rp2040_torso_head": {
                "firmware_target": "pico_micro_ros_torso",
                "serial_id": SERIAL,
                "buses": [{"id": "internal", "kind": "internal_pwm", "channels": 18}],
            }
        },
    }


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LUCY_PIPELINE_FLASH_POST_LOAD_DELAY_SEC", "0")
    build = tmp_path / "fw" / "build"
    build.mkdir(parents=True)
    (build / "pico_micro_ros_torso.uf2").write_bytes(b"uf2")
    commands: list[list[str]] = []
    monkeypatch.setattr(
        pipeline_flash, "_run_command", lambda *, cmd, **_k: commands.append(cmd)
    )
    monkeypatch.setattr(pipeline_flash, "_wait_for_usb_serial", lambda *_a, **_k: True)
    return tmp_path, commands


def _flash(tmp_path: Path):
    errors: list[str] = []
    result = pipeline_flash.run_flash_phase(
        data=_data(),
        selected_boards=None,
        boards_built_ok={"rp2040_torso_head"},
        workspace_src=tmp_path,
        picotool_timeout_seconds=30,
        usb_wait_seconds=1,
        uptime_wait_seconds=0,
        wait_uptime=None,
        feedback=lambda **_k: None,
        log_error=errors.append,
    )
    return result, errors


def _running(monkeypatch, serials):
    boards = [
        boards_detect.DetectedBoard(boards_detect.KIND_RP2040_RUNNING, s, s, "/dev/x")
        for s in serials
    ]
    monkeypatch.setattr(pipeline_flash, "detect_boards", lambda: boards)


def test_new_board_in_bootsel_gets_the_uf2_copied_without_picotool(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, commands = setup
    drive = tmp_path / "RPI-RP2"
    drive.mkdir()
    _running(monkeypatch, [])
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: [drive])
    (failed, flashed), _ = _flash(tmp_path)
    assert (failed, flashed) == ([], ["rp2040_torso_head"])
    assert (drive / "pico_micro_ros_torso.uf2").read_bytes() == b"uf2"
    assert commands == []


def test_a_running_board_is_rebooted_into_bootsel_then_gets_the_uf2_copied(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, commands = setup
    drive = tmp_path / "RPI-RP2"
    drive.mkdir()
    _running(monkeypatch, [SERIAL])
    rebooted: list[str] = []
    monkeypatch.setattr(pipeline_flash, "reboot_to_bootsel", rebooted.append)
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: [drive])
    (failed, flashed), _ = _flash(tmp_path)
    assert (failed, flashed) == ([], ["rp2040_torso_head"])
    assert rebooted == [SERIAL]
    assert (drive / "pico_micro_ros_torso.uf2").read_bytes() == b"uf2"
    assert commands == []


def test_a_board_already_in_bootsel_is_not_rebooted(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, _ = setup
    drive = tmp_path / "RPI-RP2"
    drive.mkdir()
    _running(monkeypatch, [])
    rebooted: list[str] = []
    monkeypatch.setattr(pipeline_flash, "reboot_to_bootsel", rebooted.append)
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: [drive])
    _flash(tmp_path)
    assert rebooted == []


def test_a_running_board_that_cannot_be_rebooted_fails_with_the_reason(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, _ = setup
    _running(monkeypatch, [SERIAL])

    def refuse(_serial: str) -> None:
        raise RuntimeError("the running firmware has no USB reset interface")

    monkeypatch.setattr(pipeline_flash, "reboot_to_bootsel", refuse)
    (failed, flashed), errors = _flash(tmp_path)
    assert (failed, flashed) == (["rp2040_torso_head"], [])
    assert "no USB reset interface" in errors[0]


def test_picotool_runs_without_sudo_only_when_the_usb_node_is_writable(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(pipeline_flash, "usb_node_writable", lambda _serial: True)
    assert pipeline_flash.picotool_privilege_prefix(SERIAL) == []
    monkeypatch.setattr(pipeline_flash, "usb_node_writable", lambda _serial: False)
    assert pipeline_flash.picotool_privilege_prefix(SERIAL) == ["sudo", "-n"]


def _fake_usb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: int) -> None:
    devices = tmp_path / "sys"
    nodes = tmp_path / "dev"
    device = devices / "7-1.4"
    device.mkdir(parents=True)
    (device / "serial").write_text("LUCYABC\n")
    (device / "busnum").write_text("7\n")
    (device / "devnum").write_text("98\n")
    node = nodes / "007" / "098"
    node.parent.mkdir(parents=True)
    node.write_text("")
    node.chmod(mode)
    monkeypatch.setattr(pipeline_flash, "USB_DEVICES", devices)
    monkeypatch.setattr(pipeline_flash, "USB_NODES", nodes)


def test_usb_node_writable_reads_the_node_of_the_board_with_that_serial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _fake_usb(tmp_path, monkeypatch, 0o666)
    assert pipeline_flash.usb_node_writable("lucyabc") is True
    assert pipeline_flash.usb_node_writable("other") is False
    assert pipeline_flash.usb_node_writable("") is False


def test_usb_node_not_writable_when_the_node_is_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _fake_usb(tmp_path, monkeypatch, 0o444)
    assert pipeline_flash.usb_node_writable("LUCYABC") is False


def test_a_servo2040_board_is_not_held_to_the_micro_ros_uptime_check(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, _ = setup
    drive = tmp_path / "RPI-RP2"
    drive.mkdir()
    _running(monkeypatch, [SERIAL])
    monkeypatch.setattr(pipeline_flash, "reboot_to_bootsel", lambda _serial: None)
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: [drive])
    waited: list[str] = []

    def never_published(topic: str, timeout: float) -> bool:
        waited.append(topic)
        return False

    failed, flashed = pipeline_flash.run_flash_phase(
        data=_data(),
        selected_boards=None,
        boards_built_ok={"rp2040_torso_head"},
        workspace_src=tmp_path,
        picotool_timeout_seconds=30,
        usb_wait_seconds=1,
        uptime_wait_seconds=30,
        wait_uptime=never_published,
        feedback=lambda **_k: None,
        log_error=lambda _m: None,
    )
    assert (failed, flashed) == ([], ["rp2040_torso_head"])
    assert waited == []


def test_no_board_found_fails_with_a_bootsel_hint(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, _ = setup
    _running(monkeypatch, [])
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: [])
    (failed, flashed), errors = _flash(tmp_path)
    assert failed == ["rp2040_torso_head"] and flashed == []
    assert "holding BOOTSEL" in errors[0]


def test_two_boards_in_bootsel_are_refused_instead_of_guessed(
    setup, monkeypatch: pytest.MonkeyPatch
):
    tmp_path, _ = setup
    drives = [tmp_path / "a", tmp_path / "b"]
    _running(monkeypatch, [])
    monkeypatch.setattr(pipeline_flash, "find_bootsel_drives", lambda: drives)
    (failed, _), errors = _flash(tmp_path)
    assert failed == ["rp2040_torso_head"]
    assert "unplug all but the one" in errors[0]
