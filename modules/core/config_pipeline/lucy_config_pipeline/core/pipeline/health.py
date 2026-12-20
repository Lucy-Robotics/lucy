from __future__ import annotations

from collections.abc import Callable
import os

from .selection import is_servo2040_board

HEALTH_WAIT_ENV = "LUCY_PIPELINE_HEALTH_WAIT_SEC"
DEFAULT_HEALTH_WAIT_SECONDS = 25


def health_wait_seconds() -> int:
    raw = os.environ.get(HEALTH_WAIT_ENV, "").strip()
    return int(raw) if raw.isdigit() else DEFAULT_HEALTH_WAIT_SECONDS


def sensors_joint(board: str) -> str:
    return f"{board}_sensors"


def boards_to_check(data: dict, flashed: list[str]) -> list[str]:
    boards = data.get("boards", {})
    return [b for b in flashed if is_servo2040_board(boards.get(b, {}))]


def check_boards_alive(
    boards: list[str],
    *,
    wait_alive: Callable[[str, float], bool],
    timeout_seconds: float,
    feedback: Callable[..., None],
) -> list[str]:
    unhealthy: list[str] = []
    for index, board in enumerate(boards):
        feedback(
            phase="health",
            progress=index / max(len(boards), 1),
            detail=f"checking {board} answers with live telemetry (up to {int(timeout_seconds)}s)",
            board=board,
        )
        if wait_alive(sensors_joint(board), timeout_seconds):
            feedback(
                phase="health",
                progress=(index + 1) / max(len(boards), 1),
                detail=f"{board} is alive and healthy",
                board=board,
            )
        else:
            unhealthy.append(board)
            feedback(
                phase="health",
                progress=(index + 1) / max(len(boards), 1),
                detail=f"{board} flashed but sends no telemetry: check its power and USB cable",
                board=board,
            )
    return unhealthy
