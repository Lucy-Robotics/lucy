from pathlib import Path
from types import SimpleNamespace

from lucy_config_pipeline.core import boards_detect as detect


def port(vid, pid, serial, device="/dev/ttyACM0"):
    return SimpleNamespace(vid=vid, pid=pid, serial_number=serial, device=device)


def test_running_rp2040_and_mega_are_listed_other_ports_ignored():
    ports = [
        port(0x2E8A, 0x0003, "TORSO01"),
        port(0x2341, 0x0042, "MEGA01", "/dev/ttyACM1"),
        port(0x0403, 0x6001, "FTDI"),
        port(0x2E8A, 0x0003, None),
    ]
    boards = detect.detect_boards(lambda: ports, lambda: [])
    assert [(b.kind, b.serial) for b in boards] == [
        (detect.KIND_RP2040_RUNNING, "TORSO01"),
        (detect.KIND_MEGA, "MEGA01"),
    ]


def test_bootsel_drive_is_a_new_board_without_serial(tmp_path: Path):
    boards = detect.detect_boards(lambda: [], lambda: [tmp_path])
    assert [(b.kind, b.serial, b.location) for b in boards] == [
        (detect.KIND_RP2040_BOOTSEL, "", str(tmp_path))
    ]


def test_only_volumes_with_the_rp2_marker_are_bootsel_drives(tmp_path: Path):
    good = tmp_path / "RPI-RP2"
    good.mkdir()
    (good / "INFO_UF2.txt").write_text("Model: Raspberry Pi RP2\n", "utf-8")
    other = tmp_path / "USBSTICK"
    other.mkdir()
    (other / "INFO_UF2.txt").write_text("Model: Something Else\n", "utf-8")
    (tmp_path / "PLAIN").mkdir()
    assert detect.find_bootsel_drives([tmp_path]) == [good]


def labelled_device(tmp_path: Path) -> Path:
    labels = tmp_path / "by-label"
    labels.mkdir()
    device = tmp_path / "sdc1"
    device.write_text("", "utf-8")
    (labels / "RPI-RP2").symlink_to(device)
    return labels


def test_an_unmounted_bootsel_drive_is_mounted_through_udisks(tmp_path: Path):
    calls = []
    detect.mount_bootsel_devices(
        labelled_device(tmp_path),
        run=lambda command, **kwargs: calls.append(command),
        is_mounted=lambda device: False,
        udisksctl="/bin/udisksctl",
    )
    assert calls == [
        [
            "/bin/udisksctl",
            "mount",
            "--no-user-interaction",
            "-b",
            str((tmp_path / "sdc1").resolve()),
        ]
    ]


def test_an_already_mounted_bootsel_drive_is_left_alone(tmp_path: Path):
    calls = []
    detect.mount_bootsel_devices(
        labelled_device(tmp_path),
        run=lambda command, **kwargs: calls.append(command),
        is_mounted=lambda device: True,
        udisksctl="/bin/udisksctl",
    )
    assert calls == []


def test_nothing_is_mounted_without_a_bootsel_device_or_without_udisks(tmp_path: Path):
    calls = []
    empty = tmp_path / "empty"
    empty.mkdir()
    detect.mount_bootsel_devices(
        empty,
        run=lambda command, **kwargs: calls.append(command),
        is_mounted=lambda device: False,
        udisksctl="/bin/udisksctl",
    )
    detect.mount_bootsel_devices(
        labelled_device(tmp_path),
        run=lambda command, **kwargs: calls.append(command),
        is_mounted=lambda device: False,
        udisksctl="",
    )
    assert calls == []


def test_a_failing_udisks_never_breaks_detection(tmp_path: Path):
    def broken(command, **kwargs):
        raise OSError("no polkit")

    detect.mount_bootsel_devices(
        labelled_device(tmp_path),
        run=broken,
        is_mounted=lambda device: False,
        udisksctl="/bin/udisksctl",
    )


def test_running_serials_and_generated_serial():
    boards = detect.detect_boards(lambda: [port(0x2E8A, 3, "A")], lambda: [])
    assert detect.running_serials(boards) == {"A"}
    assert detect.generated_serial("rp2040_torso_head") == "lucyrp2040torsohead"


def test_the_generated_serial_passes_the_config_validator():
    from lucy_config_generator.schema import _SERIAL_ID_RE

    assert _SERIAL_ID_RE.fullmatch(detect.generated_serial("rp2040_torso_head"))
    assert _SERIAL_ID_RE.fullmatch(detect.generated_serial("left-arm 2"))
