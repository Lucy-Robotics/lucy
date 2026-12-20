from types import SimpleNamespace

from lucy_config_pipeline.core.pipeline import bootsel_reboot
import pytest


class USBError(Exception):
    pass


class FakeDevice:
    def __init__(self, serial, interfaces, fail_transfer=False):
        self.serial_number = serial
        self._configuration = [
            [
                SimpleNamespace(
                    bInterfaceClass=cls,
                    bInterfaceSubClass=sub,
                    bInterfaceProtocol=proto,
                    bInterfaceNumber=number,
                )
                for number, (cls, sub, proto) in enumerate(interfaces)
            ]
        ]
        self.transfers = []
        self.fail_transfer = fail_transfer

    def __iter__(self):
        return iter(self._configuration)

    def ctrl_transfer(self, *args):
        self.transfers.append(args)
        if self.fail_transfer:
            raise USBError("device reset")


def loader(devices):
    core = SimpleNamespace(
        USBError=USBError, find=lambda **kw: iter(devices) if kw["find_all"] else None
    )
    return lambda: (core, SimpleNamespace())


CDC = (0x02, 0x02, 0x01)
RESET = (0xFF, 0x00, 0x01)


def test_the_bootsel_request_goes_to_the_reset_interface_of_the_board_with_that_serial():
    other = FakeDevice("OTHER", [CDC, RESET])
    board = FakeDevice("LUCY1", [CDC, RESET])
    bootsel_reboot.reboot_to_bootsel("LUCY1", loader([other, board]))
    assert other.transfers == []
    assert board.transfers == [(0x21, 0x01, 0, 1)]


def test_the_device_resetting_during_the_request_is_not_an_error():
    board = FakeDevice("LUCY1", [RESET], fail_transfer=True)
    bootsel_reboot.reboot_to_bootsel("LUCY1", loader([board]))
    assert len(board.transfers) == 1


def test_a_firmware_without_a_reset_interface_says_how_to_flash_once():
    board = FakeDevice("LUCY1", [CDC])
    with pytest.raises(RuntimeError, match="holding BOOTSEL once"):
        bootsel_reboot.reboot_to_bootsel("LUCY1", loader([board]))


def test_no_board_with_that_serial_is_an_error():
    with pytest.raises(RuntimeError, match="no board with USB serial LUCY1"):
        bootsel_reboot.reboot_to_bootsel(
            "LUCY1", loader([FakeDevice("OTHER", [RESET])])
        )


def test_a_device_whose_serial_cannot_be_read_is_skipped():
    class Unreadable(FakeDevice):
        @property
        def serial_number(self):
            raise ValueError("no string")

        @serial_number.setter
        def serial_number(self, _value):
            pass

    board = FakeDevice("LUCY1", [RESET])
    bootsel_reboot.reboot_to_bootsel(
        "LUCY1", loader([Unreadable(None, [RESET]), board])
    )
    assert len(board.transfers) == 1


def test_waiting_returns_as_soon_as_the_drive_appears():
    answers = iter([[], [], ["drive"]])
    sleeps: list[float] = []
    drives = bootsel_reboot.wait_for_bootsel_drive(
        lambda: next(answers), 10, sleep=sleeps.append, clock=lambda: 0.0
    )
    assert drives == ["drive"]
    assert sleeps == [0.5, 0.5]


def test_waiting_gives_up_after_the_timeout():
    ticks = iter([0.0, 1.0, 2.0, 3.0])
    drives = bootsel_reboot.wait_for_bootsel_drive(
        lambda: [], 2, sleep=lambda _s: None, clock=lambda: next(ticks)
    )
    assert drives == []
