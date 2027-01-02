# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import numpy as np

HEADER = b"\xff\xff"
SYNC_READ = 0x82
SYNC_WRITE = 0x83
SHORTEST_SYNC_FRAME = 6
REGISTERS = 256
LOCK = 55
LOCKED_REGISTERS = range(5, 40)


def _checksum(body: bytes) -> int:
    return ~sum(body) & 0xFF


def sign_magnitude(values: np.ndarray, sign_bit: int) -> np.ndarray:
    return np.abs(values) | (values < 0) << sign_bit


def from_sign_magnitude(words: np.ndarray, sign_bit: int) -> np.ndarray:
    magnitudes = words & (1 << sign_bit) - 1
    return np.where(words >> sign_bit & 1, -magnitudes, magnitudes)


class FeetechServos:
    def __init__(self, count: int) -> None:
        self.memory = np.zeros((count, REGISTERS), dtype=np.uint8)
        self.memory[:, LOCK] = 1
        self._received = bytearray()

    def words(self, register: int) -> np.ndarray:
        low, high = self.memory[:, register : register + 2].astype(int).T
        return low | high << 8

    def set_words(self, register: int, values: np.ndarray) -> None:
        self.memory[:, register] = values & 0xFF
        self.memory[:, register + 1] = values >> 8

    def answer(self, received: bytes) -> bytes:
        self._received += received
        replies = b""
        while frame := self._next_frame():
            replies += self._execute(frame)
        return replies

    def _next_frame(self) -> bytes | None:
        while (start := self._received.find(HEADER)) >= 0:
            del self._received[:start]
            if len(self._received) < 4 or len(self._received) < self._received[3] + 4:
                return None
            end = self._received[3] + 4
            frame = bytes(self._received[2:end])
            if len(frame) >= SHORTEST_SYNC_FRAME and _checksum(frame[:-1]) == frame[-1]:
                del self._received[:end]
                return frame
            del self._received[0]
        return None

    def _execute(self, frame: bytes) -> bytes:
        _, _, instruction, register, length, *parameters, _ = frame
        if instruction == SYNC_READ:
            return b"".join(
                self._reply(servo, register, length)
                for servo in parameters
                if 1 <= servo <= len(self.memory)
            )
        if instruction == SYNC_WRITE:
            for start in range(0, len(parameters), length + 1):
                servo, *values = parameters[start : start + length + 1]
                if 1 <= servo <= len(self.memory):
                    self._write(self.memory[servo - 1], register, values)
        return b""

    def _reply(self, servo: int, register: int, length: int) -> bytes:
        values = self.memory[servo - 1, register : register + length].tobytes()
        body = bytes([servo, length + 2, 0]) + values
        return HEADER + body + bytes([_checksum(body)])

    def _write(self, memory: np.ndarray, register: int, values: list[int]) -> None:
        if not (memory[LOCK] and register in LOCKED_REGISTERS):
            memory[register : register + len(values)] = values
