from __future__ import annotations


class LinkTracker:
    def __init__(self) -> None:
        self._seen_answering: set[str] = set()

    def answering(self, lost_by_joint: dict[str, bool]) -> bool | None:
        if not lost_by_joint:
            return None
        self._seen_answering.update(
            joint for joint, lost in lost_by_joint.items() if not lost
        )
        if not self._seen_answering:
            return False
        return not any(
            lost_by_joint.get(joint, False) for joint in self._seen_answering
        )
