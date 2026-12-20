from __future__ import annotations

from dataclasses import dataclass

MAX_STEP_DEG = 2.0


@dataclass(frozen=True)
class JogLimits:
    min_deg: float
    max_deg: float
    rest_deg: float
    max_step_deg: float = MAX_STEP_DEG

    def __post_init__(self) -> None:
        if not self.min_deg <= self.rest_deg <= self.max_deg:
            raise ValueError(
                f"rest {self.rest_deg} must lie in [{self.min_deg}, {self.max_deg}]"
            )
        if self.max_step_deg <= 0:
            raise ValueError("max_step_deg must be positive")


def clamp(value: float, limits: JogLimits) -> float:
    return min(max(value, limits.min_deg), limits.max_deg)


def plan_jog(current: float | None, target: float, limits: JogLimits) -> list[float]:
    goal = clamp(target, limits)
    start = limits.rest_deg if current is None else clamp(current, limits)
    steps = [start] if current is None else []
    position = start
    while abs(goal - position) > limits.max_step_deg:
        position += limits.max_step_deg if goal > position else -limits.max_step_deg
        steps.append(position)
    if not steps or steps[-1] != goal:
        steps.append(goal)
    return steps
