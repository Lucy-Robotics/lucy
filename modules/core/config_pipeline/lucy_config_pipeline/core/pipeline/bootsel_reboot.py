from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import time
from types import ModuleType

RASPBERRY_PI_VENDOR = 0x2E8A
RESET_INTERFACE_CLASS = 0xFF
RESET_INTERFACE_SUBCLASS = 0x00
RESET_INTERFACE_PROTOCOL = 0x01
RESET_REQUEST_TYPE = 0x21
RESET_REQUEST_BOOTSEL = 0x01

NO_RESET_INTERFACE = (
    "the running firmware has no USB reset interface: plug the board in while "
    "holding BOOTSEL once, then later flashes need no button"
)


def _load_usb() -> tuple[ModuleType, ModuleType]:
    import usb.core
    import usb.util

    return usb.core, usb.util


def reset_interface_number(device) -> int | None:
    for configuration in device:
        for interface in configuration:
            if (
                interface.bInterfaceClass == RESET_INTERFACE_CLASS
                and interface.bInterfaceSubClass == RESET_INTERFACE_SUBCLASS
                and interface.bInterfaceProtocol == RESET_INTERFACE_PROTOCOL
            ):
                return int(interface.bInterfaceNumber)
    return None


def _serial_of(device, usb_core) -> str:
    try:
        return str(device.serial_number or "")
    except (ValueError, NotImplementedError, usb_core.USBError):
        return ""


def reboot_to_bootsel(
    serial: str, load_usb: Callable[[], tuple[ModuleType, ModuleType]] = _load_usb
) -> None:
    usb_core, _usb_util = load_usb()
    for device in usb_core.find(find_all=True, idVendor=RASPBERRY_PI_VENDOR):
        if _serial_of(device, usb_core) != serial:
            continue
        interface = reset_interface_number(device)
        if interface is None:
            raise RuntimeError(NO_RESET_INTERFACE)
        try:
            device.ctrl_transfer(
                RESET_REQUEST_TYPE, RESET_REQUEST_BOOTSEL, 0, interface
            )
        except usb_core.USBError:
            pass
        return
    raise RuntimeError(f"no board with USB serial {serial} found to reboot")


def wait_for_bootsel_drive(
    find_drives: Callable[[], list[Path]],
    timeout_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[Path]:
    deadline = clock() + timeout_seconds
    while True:
        drives = find_drives()
        if drives or clock() >= deadline:
            return drives
        sleep(0.5)
