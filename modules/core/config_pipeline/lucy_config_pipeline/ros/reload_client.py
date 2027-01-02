from __future__ import annotations

from collections.abc import Callable
import re
import time

from rclpy.client import Client
from std_srvs.srv import Trigger

from .lucyd_client import LucydClient, LucydError
from .ros_wait import wait_for_future

# The reasons lucyd gives a unit it failed because of a dependency (`lost_reason` in
# apps/lucyd/crates/lucyd/src/scheduler.rs): any other reason is the unit's own failure.
_DEPENDENCY_REASON = re.compile(r"dependency \S+ (failed|is not active)")


def _dependency_failure(reason: str | None) -> bool:
    return reason is not None and _DEPENDENCY_REASON.fullmatch(reason) is not None


def make_reload(
    client: Client,
    *,
    service: str,
    timeout_seconds: float,
    restart_timeout_seconds: float,
    progress: Callable[..., None],
    cancelled: Callable[[], bool],
) -> Callable[[], tuple[bool, str]]:
    def reload() -> tuple[bool, str]:
        progress(phase="reload", progress=0.0, detail="restarting control stack")
        if not client.wait_for_service(timeout_sec=timeout_seconds):
            return False, f"service {service} not available"
        if cancelled():
            return False, "reload cancelled"
        future = client.call_async(Trigger.Request())

        # The reload client lives in its own ReentrantCallbackGroup, so the
        # MultiThreadedExecutor can dispatch the response on a different thread
        # while this _execute call stays parked here.
        completed = wait_for_future(future, restart_timeout_seconds)
        if cancelled():
            return False, "reload cancelled"
        if not completed:
            return False, f"reload timed out after {restart_timeout_seconds}s"
        resp = future.result()
        if resp is None:
            return False, "reload service call failed"
        if not resp.success:
            return False, resp.message or "reload failed"
        progress(phase="reload", progress=1.0, detail=resp.message or "reload complete")
        return True, resp.message or "reload complete"

    return reload


def make_lucyd_reload(
    client: LucydClient,
    *,
    unit: str,
    progress: Callable[..., None],
    cancelled: Callable[[], bool],
    timeout_seconds: float = 120.0,
    poll_seconds: float = 0.5,
    failure_grace_seconds: float = 3.0,
) -> Callable[[], tuple[bool, str]]:
    """
    Reload by asking lucyd to restart ``unit`` (e.g. ``hardware.stack@arm``).

    lucyd answers ``restart`` as soon as the jobs are queued, so the reload polls
    ``list``. It waits while the target or any unit of its requires+wants closure has
    a job. It fails only when the target or a hard require is failed with no job, or
    when a want that was active before the restart is now failed with no job. A want
    already failed before is ignored while it fails the same way: on its own before and
    after (``calibrated@`` on an uncalibrated arm), or because of a dependency before and
    after (``control@`` and ``controllers@`` there). A want that failed because of a
    dependency before and fails on its own after does count: once the arm is calibrated,
    ``controllers@`` failing on its own leaves the robot with no controllers.

    ``get`` does not expose the restart policy, so a failure must last
    ``failure_grace_seconds`` (longer than a default ``restart_sec``) before it counts:
    a unit waiting to be restarted by its own policy sits failed with no job.
    """

    def describe(name: str) -> dict | None:
        try:
            return client.request({"cmd": "get", "unit": name}).get("unit") or {}
        except LucydError as error:
            # Only "unknown unit" is skipped; a transport error must not be swallowed.
            if name != unit and "is not loaded" in str(error):
                return None
            raise

    def closure() -> tuple[set[str], set[str], dict[str, int], dict[str, str]]:
        """
        Return (hard requires with the target, whole closure, since, reasons).

        ``since`` is ``since_unix_ms`` by unit, ``reasons`` the failure reason by unit.
        """
        hard: set[str] = set()
        every: set[str] = set()
        since: dict[str, int] = {}
        reasons: dict[str, str] = {}
        todo = [(unit, True)]
        while todo:
            name, is_hard = todo.pop()
            if is_hard and name not in hard:
                hard.add(name)
            elif name in every:
                continue
            every.add(name)
            detail = describe(name)
            if detail is None:
                continue
            if detail.get("since_unix_ms") is not None:
                since[name] = detail["since_unix_ms"]
            if detail.get("reason") is not None:
                reasons[name] = detail["reason"]
            deps = detail.get("dependencies", {})
            todo.extend((n, is_hard) for n in deps.get("requires", []))
            todo.extend((n, False) for n in deps.get("wants", []))
        return hard, every, since, reasons

    def snapshot(watched: set[str]) -> dict[str, dict]:
        return {u["name"]: u for u in client.list_units() if u.get("name") in watched}

    def restarted(since: dict[str, int]) -> bool:
        for name, previous in since.items():
            detail = describe(name)
            if detail and detail.get("since_unix_ms") != previous:
                return True
        return False

    def now_fails_on_its_own(name: str, reasons: dict[str, str]) -> bool:
        """Tell whether a want failed by dependency before the restart and on its own now."""
        if not _dependency_failure(reasons.get(name)):
            return False
        detail = describe(name)
        return detail is not None and not _dependency_failure(detail.get("reason"))

    def reload() -> tuple[bool, str]:
        progress(phase="reload", progress=0.0, detail=f"restarting {unit} via lucyd")
        if cancelled():
            return False, "reload cancelled"
        try:
            hard, watched, since, reasons = closure()
            before = snapshot(watched)
            seen = False
            failing_since: float | None = None
            client.restart(unit)
            deadline = time.monotonic() + timeout_seconds
            while True:
                if cancelled():
                    return False, "reload cancelled"
                units = snapshot(watched)
                # Nothing is decided until the restart is observed (a job, a state or
                # start time change), so the first poll cannot read the old state.
                seen = (
                    seen
                    or any(
                        u.get("job") or u.get("state") != before.get(n, {}).get("state")
                        for n, u in units.items()
                    )
                    or restarted(since)
                )
                if seen:
                    if unit not in units:
                        return (
                            False,
                            f"lucyd restart of `{unit}` failed: {unit} disappeared",
                        )
                    if not any(u.get("job") for u in units.values()):
                        bad = sorted(
                            n
                            for n, u in units.items()
                            if u.get("state") == "failed"
                            and (
                                n in hard
                                or before.get(n, {}).get("state") == "active"
                                or now_fails_on_its_own(n, reasons)
                            )
                        )
                        if not bad:
                            failing_since = None
                            if units[unit].get("state") == "active":
                                break
                        else:
                            now = time.monotonic()
                            failing_since = failing_since or now
                            if now - failing_since >= failure_grace_seconds:
                                return (
                                    False,
                                    f"lucyd restart of `{unit}` failed: {bad[0]} failed",
                                )
                    else:
                        failing_since = None
                if time.monotonic() >= deadline:
                    return (
                        False,
                        f"restart of `{unit}` not complete after {timeout_seconds}s",
                    )
                time.sleep(poll_seconds)
        except LucydError as error:
            return False, f"lucyd restart of `{unit}` failed: {error}"
        progress(phase="reload", progress=1.0, detail="restart complete")
        return True, "restart complete"

    return reload
