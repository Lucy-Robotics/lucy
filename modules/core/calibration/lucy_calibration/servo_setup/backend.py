from __future__ import annotations

from typing import Protocol


class ServoBackend(Protocol):
    def set_angle(self, board: str, bus: str, channel: int, deg: float) -> None: ...

    def release(self, board: str, bus: str, channel: int) -> None: ...

    def scan_i2c(self, board: str) -> list[int]: ...


class SimServoBackend:
    def __init__(self, i2c_addresses: dict[str, list[int]] | None = None) -> None:
        self.i2c_addresses = i2c_addresses or {}
        self.angles: dict[tuple[str, str, int], float] = {}
        self.history: list[tuple[str, str, int, float | None]] = []

    def set_angle(self, board: str, bus: str, channel: int, deg: float) -> None:
        self.angles[(board, bus, channel)] = deg
        self.history.append((board, bus, channel, deg))

    def release(self, board: str, bus: str, channel: int) -> None:
        self.angles.pop((board, bus, channel), None)
        self.history.append((board, bus, channel, None))

    def scan_i2c(self, board: str) -> list[int]:
        return list(self.i2c_addresses.get(board, []))
