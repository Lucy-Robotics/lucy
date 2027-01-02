from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field


class FlashNotConfirmed(Exception):
    pass


@dataclass
class FlashReport:
    expected: list[str]
    confirmed: list[str]
    failures: dict[str, Exception] = field(default_factory=dict)

    def failure_lines(self) -> list[str]:
        return [flash_failure(board, exc) for board, exc in self.failures.items()]

    def unanswered_lines(self) -> list[str]:
        return [
            f"flash not confirmed for board {board}: no result"
            for board in self.expected
            if board not in self.confirmed and board not in self.failures
        ]

    def summary(self) -> str:
        if all(isinstance(exc, FlashNotConfirmed) for exc in self.failures.values()):
            return "flash not confirmed"
        return "flash failed"


def flash_failure(board: str, exc: Exception) -> str:
    outcome = "not confirmed" if isinstance(exc, FlashNotConfirmed) else "failed"
    return f"flash {outcome} for board {board}: {exc}"
