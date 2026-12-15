"""Talk to the host firmware's maintenance socket, the only way to reach the servo bus."""

from __future__ import annotations

import json

from lucy_calibration.firmware_link import channel_path, connect

# set_half_turn verifies EEPROM writes on six servos, with a delay after each one.
REPLY_TIMEOUT_S = 10.0


def records_argument(records: list[dict]) -> str:
    """Encode EEPROM records as ``id:homing_offset:min_limit:max_limit`` entries."""
    return ",".join(
        f"{r['id']}:{r['homing_offset']}:{r['min_limit']}:{r['max_limit']}"
        for r in records
    )


def protection_argument(entries: list[dict]) -> str:
    """Encode servo protections as ``id:max_torque:protection_current:overload_torque``."""
    return ",".join(
        f"{e['id']}:{e['max_torque']}:{e['protection_current']}:{e['overload_torque']}"
        for e in entries
    )


class FirmwareUnreachable(RuntimeError):
    """The firmware process is not running, or stopped answering."""


class FirmwareBackend:
    """One connection to the firmware, reopened as needed. Not thread-safe."""

    def __init__(self, node: str) -> None:
        self._node = node
        self._channel = None

    def close(self) -> None:
        if self._channel is not None:
            self._channel.close()
        self._channel = None

    def _ask(self, line: str) -> dict:
        try:
            if self._channel is None:
                self._channel = connect(channel_path(self._node), REPLY_TIMEOUT_S)
            self._channel.sendall(line.encode("utf-8") + b"\n")
            reply = self._channel.readline()
            if not reply:
                raise OSError("connection closed")
            return json.loads(reply)
        except (OSError, ValueError) as e:
            self.close()
            raise FirmwareUnreachable(str(e)) from e

    def status(self) -> dict:
        return self._ask("status")

    def select(self, serial: str) -> dict:
        return self._ask(f"select {serial}")

    def read_homing(self) -> dict:
        return self._ask("read_homing")

    def set_half_turn(self, serial: str) -> dict:
        return self._ask(f"set_half_turn {serial}")

    def restore_homing(self, serial: str, records: list[dict]) -> dict:
        return self._ask(f"restore_homing {serial} {records_argument(records)}")

    def set_protection(self, serial: str, entries: list[dict]) -> dict:
        return self._ask(f"set_protection {serial} {protection_argument(entries)}")

    def begin_joint(self, _joint_id: int) -> None:
        """Nothing to do: a person moves the real arm."""
