from __future__ import annotations

from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass
import getpass
import os
from pathlib import Path
import string
import sys

RP2040_USB_VID = 0x2E8A
MEGA_USB_IDS = {(0x2341, 0x0042)}
BOOTSEL_MARKER = "INFO_UF2.txt"
BOOTSEL_MODEL = "RP2"

KIND_RP2040_RUNNING = "rp2040_running"
KIND_RP2040_BOOTSEL = "rp2040_bootsel"
KIND_MEGA = "arduino_mega"


@dataclass(frozen=True)
class DetectedBoard:
    kind: str
    serial: str
    label: str
    location: str


def _list_serial_ports() -> list:
    from serial.tools import list_ports

    return list(list_ports.comports())


def _mount_roots() -> list[Path]:
    if sys.platform == "win32":
        return [Path(f"{letter}:\\") for letter in string.ascii_uppercase]
    user = os.environ.get("USER") or getpass.getuser()
    return [
        Path("/media") / user,
        Path("/run/media") / user,
        Path("/media"),
        Path("/Volumes"),
    ]


def find_bootsel_drives(roots: Iterable[Path] | None = None) -> list[Path]:
    drives: list[Path] = []
    for root in roots if roots is not None else _mount_roots():
        candidates = [root] if (root / BOOTSEL_MARKER).is_file() else []
        if not candidates and root.is_dir() and sys.platform != "win32":
            candidates = [c for c in sorted(root.iterdir()) if c.is_dir()]
        for candidate in candidates:
            marker = candidate / BOOTSEL_MARKER
            try:
                if marker.is_file() and BOOTSEL_MODEL in marker.read_text(
                    encoding="utf-8", errors="replace"
                ):
                    drives.append(candidate)
            except OSError:
                continue
    return drives


def detect_boards(
    list_serial_ports: Callable[[], list] = _list_serial_ports,
    bootsel_drives: Callable[[], list[Path]] = find_bootsel_drives,
) -> list[DetectedBoard]:
    boards: list[DetectedBoard] = []
    for port in list_serial_ports():
        if port.vid == RP2040_USB_VID and port.serial_number:
            boards.append(
                DetectedBoard(
                    KIND_RP2040_RUNNING,
                    port.serial_number,
                    f"RP2040 board {port.serial_number}",
                    port.device,
                )
            )
        elif (port.vid, port.pid) in MEGA_USB_IDS and port.serial_number:
            boards.append(
                DetectedBoard(
                    KIND_MEGA,
                    port.serial_number,
                    f"Arduino Mega {port.serial_number}",
                    port.device,
                )
            )
    for drive in bootsel_drives():
        boards.append(
            DetectedBoard(
                KIND_RP2040_BOOTSEL,
                "",
                "New RP2040 board waiting for its first firmware (BOOTSEL)",
                str(drive),
            )
        )
    return boards


def running_serials(boards: Iterable[DetectedBoard]) -> set[str]:
    return {b.serial for b in boards if b.kind == KIND_RP2040_RUNNING}


def generated_serial(board_id: str) -> str:
    return f"lucy-{board_id}".replace("_", "-")
