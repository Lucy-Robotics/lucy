from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import threading
import time

from .flash_report import flash_failure
from .flash_report import FlashNotConfirmed
from .request import PipelineCancelled
from .selection import board_build_plan
from .selection import boards_with_serial
from .selection import is_mega_board
from .selection import mega_artifact_dir
from .selection import resolve_firmware_paths


def run_flash_phase(
    *,
    data: dict,
    selected_boards: set[str] | None,
    boards_built_ok: set[str],
    workspace_src: Path | None,
    artifact_dir: Path | None = None,
    picotool_timeout_seconds: int,
    usb_wait_seconds: int,
    uptime_wait_seconds: int,
    wait_uptime: Callable[[str, float], bool] | None,
    feedback: Callable[..., None],
    log_error: Callable[[str], None],
    locks: ExitStack | None = None,
    before_write: Callable[[], None] = lambda: None,
    on_confirmed: Callable[[str], None] = lambda _board: None,
    on_failed: Callable[[str, Exception], None] = lambda _board, _exc: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> tuple[list[str], list[str]]:
    """
    Flash built UF2 images with picotool.

    Only boards present in ``boards_built_ok`` are considered. Boards without a
    non-empty ``serial_id`` are skipped (not counted as failure).

    After USB serial re-enumeration, optionally waits for an uptime message on
    the board uptime topic (see ``_uptime_topic``) when ``wait_uptime`` is set.

    Returns ``(failed_board_ids, flashed_board_ids)`` in stable board order.
    """
    paths = resolve_firmware_paths(data, workspace_src, artifact_dir)
    plan = board_build_plan(data, selected_boards)
    flashable = [(b, t) for b, t in plan if b in boards_built_ok]
    boards_map = data.get("boards", {})
    needs_uf2 = any(not is_mega_board(boards_map.get(b, {})) for b, _ in flashable)
    if needs_uf2 and not paths.build_dir.is_dir():
        raise FileNotFoundError(paths.build_dir)
    total = max(len(flashable), 1)
    with_serial = boards_with_serial(data, selected_boards)

    failed: list[str] = []
    flashed: list[str] = []

    for step_i, (board, target) in enumerate(flashable):

        def report(fraction: float, detail: str, *, row=step_i, board=board) -> None:
            feedback(
                phase="flash",
                progress=min(1.0, (row + fraction) / total),
                detail=detail,
                board=board,
            )

        if board not in with_serial:
            report(0.99, f"skip flash for {board}: no serial_id")
            continue
        if cancelled():
            raise PipelineCancelled(f"before flashing {board}", [])

        boards_entry = boards_map[board]
        serial = str(boards_entry["serial_id"]).strip()
        try:
            if is_mega_board(boards_entry):
                _flash_mega(
                    board,
                    serial,
                    paths,
                    picotool_timeout_seconds,
                    feedback,
                    step_i / total,
                    locks,
                    before_write,
                )
            else:
                _flash_pico(
                    board,
                    serial,
                    paths.build_dir / f"{target}.uf2",
                    timeout_seconds=picotool_timeout_seconds,
                    feedback=feedback,
                    report=report,
                    stream_progress=min(1.0, (step_i + 0.25) / total),
                    before_write=before_write,
                )
                _confirm_pico(
                    boards_entry,
                    serial,
                    usb_wait_seconds=usb_wait_seconds,
                    uptime_wait_seconds=uptime_wait_seconds,
                    wait_uptime=wait_uptime,
                    report=report,
                )
        except Exception as exc:
            failed.append(board)
            on_failed(board, exc)
            reason = flash_failure(board, exc)
            log_error(reason)
            report(0.9, reason)
            continue
        flashed.append(board)
        on_confirmed(board)
        report(0.95, f"flash completed for {board}")

    feedback(
        phase="flash",
        progress=1.0,
        detail="flash phase completed",
        board="",
    )
    return failed, flashed


def _flash_pico(
    board: str,
    serial: str,
    uf2: Path,
    *,
    timeout_seconds: int,
    feedback: Callable[..., None],
    report: Callable[[float, str], None],
    stream_progress: float,
    before_write: Callable[[], None],
) -> None:
    if not uf2.is_file():
        raise FileNotFoundError(f"missing UF2 for flash: {uf2}")
    report(0.1, f"picotool load {uf2.name}")
    before_write()
    _run_command(
        phase="flash",
        board=board,
        cmd=["sudo", "picotool", "load", str(uf2), "-f", "--ser", serial],
        cwd=uf2.parent,
        timeout_seconds=timeout_seconds,
        feedback=feedback,
        stream_progress=stream_progress,
    )


def _confirm_pico(
    boards_entry: dict,
    serial: str,
    *,
    usb_wait_seconds: int,
    uptime_wait_seconds: int,
    wait_uptime: Callable[[str, float], bool] | None,
    report: Callable[[float, str], None],
) -> None:
    try:
        # ``picotool load`` already reboots the board into application mode; a
        # follow-up ``picotool reboot`` races USB re-enumeration and often
        # fails (e.g. exit 249) while the device is offline.
        post_load_delay = float(
            os.environ.get("LUCY_PIPELINE_FLASH_POST_LOAD_DELAY_SEC", "1")
        )
        if post_load_delay > 0:
            time.sleep(post_load_delay)
        report(0.5, f"waiting up to {usb_wait_seconds}s for USB serial")
        if not _wait_for_usb_serial(serial, usb_wait_seconds):
            raise TimeoutError(
                f"USB serial did not become ready within {usb_wait_seconds}s"
            )
        if wait_uptime is not None and uptime_wait_seconds > 0:
            topic = _uptime_topic(boards_entry)
            report(
                0.75, f"waiting for uptime on {topic} (up to {uptime_wait_seconds}s)"
            )
            if not wait_uptime(topic, float(uptime_wait_seconds)):
                raise TimeoutError(
                    f"no uptime message on {topic!r} within {uptime_wait_seconds}s"
                )
    except Exception as exc:
        raise FlashNotConfirmed(f"firmware was sent, but {exc}") from exc


def _uptime_topic(boards_entry: dict) -> str:
    """Resolve the absolute uptime topic name."""
    raw = boards_entry.get("topic_uptime")
    if isinstance(raw, str):
        t = raw.strip()
        if t:
            return t if t.startswith("/") else f"/{t}"
    env = os.environ.get("LUCY_PIPELINE_UPTIME_TOPIC", "").strip()
    if env:
        return env if env.startswith("/") else f"/{env}"
    return "/uptime_publisher"


MEGA_USB_ID = (0x2341, 0x0042)


def _flash_mega(
    board: str,
    serial: str,
    paths,
    timeout_seconds: int,
    feedback: Callable[..., None],
    progress: float,
    locks: ExitStack | None,
    before_write: Callable[[], None],
) -> None:
    """Flash the board's ELF with avrdude onto the Mega whose USB serial is ``serial``."""
    elf = mega_artifact_dir(paths) / f"{board}.elf"
    if not elf.is_file():
        raise FileNotFoundError(f"missing ELF for flash: {elf}")
    port = mega_port(serial)
    feedback(
        phase="flash",
        progress=progress,
        detail=f"avrdude {elf.name} -> {port}",
        board=board,
    )
    with ExitStack() as own:
        (locks or own).enter_context(mega_flash_lock(serial))
        before_write()
        _run_command(
            phase="flash",
            board=board,
            cmd=[
                "avrdude",
                "-p",
                "atmega2560",
                "-c",
                "wiring",
                "-P",
                port,
                "-b",
                "115200",
                "-D",
                "-U",
                f"flash:w:{elf}:e",
            ],
            cwd=elf.parent,
            timeout_seconds=timeout_seconds,
            feedback=feedback,
            stream_progress=progress,
        )


@contextmanager
def mega_flash_lock(serial: str):
    """
    Keep this Mega's mcu_bridge off the port while avrdude owns it.

    The bridge closes the port once it sees the lock file and reconnects once it is gone,
    so it never has to be stopped. It can hold the port for 2 s after opening it (the Mega
    resets), so wait longer than that before avrdude opens it.
    """
    lock = Path(f"/tmp/.lucy_mcu_flashing_{serial}")
    lock.parent.mkdir(
        exist_ok=True
    )  # no /tmp on Windows; the bridge reads the same path
    lock.touch()
    try:
        time.sleep(3.0)
        yield
    finally:
        lock.unlink(missing_ok=True)


def mega_port(serial_id: str) -> str:
    """Return the serial device of the plugged Arduino Mega with this USB serial number."""
    from serial.tools import list_ports

    megas = [p for p in list_ports.comports() if (p.vid, p.pid) == MEGA_USB_ID]
    for p in megas:
        if p.serial_number == serial_id:
            return p.device
    found = ", ".join(f"{p.device}={p.serial_number}" for p in megas) or "none"
    raise RuntimeError(
        f"no Arduino Mega with USB serial {serial_id} plugged in (found: {found})"
    )


def _wait_for_usb_serial(serial_id: str, timeout_seconds: int) -> bool:
    """Return whether a /dev/serial/by-id entry containing ``serial_id`` resolves."""
    needle = serial_id.strip().lower()
    if not needle:
        return False
    deadline = time.monotonic() + max(0.1, float(timeout_seconds))
    by_id = Path("/dev/serial/by-id")
    while time.monotonic() < deadline:
        if by_id.is_dir():
            for entry in by_id.iterdir():
                name = entry.name.lower()
                if needle not in name:
                    continue
                try:
                    resolved = entry.resolve()
                    if resolved.exists():
                        return True
                except OSError:
                    continue
        time.sleep(0.5)
    return False


def _run_command(
    *,
    phase: str,
    board: str,
    cmd: list[str],
    cwd: Path,
    timeout_seconds: int,
    feedback: Callable[..., None],
    stream_progress: float = 0.0,
) -> None:
    process = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert process.stdout is not None
    # The timeout has to arm before the read loop: that loop runs until the pipe
    # closes, so a child that hangs without exiting never reaches process.wait().
    # Killing closes the pipe, which ends the loop.
    watchdog = threading.Timer(timeout_seconds, process.kill)
    watchdog.start()
    emitted = 0
    try:
        for line in process.stdout:
            text = line.strip()
            if not text:
                continue
            if emitted < 200:
                feedback(
                    phase=phase, progress=stream_progress, detail=text, board=board
                )
            emitted += 1
        return_code = process.wait()
    finally:
        timed_out = not watchdog.is_alive()
        watchdog.cancel()
    if timed_out:
        raise TimeoutError(
            f"command timed out after {timeout_seconds}s: {' '.join(cmd)}"
        )
    if return_code != 0:
        raise RuntimeError(f"command failed ({return_code}): {' '.join(cmd)}")


def flash_picotool_timeout_seconds() -> int:
    return int(os.environ.get("LUCY_PIPELINE_FLASH_TIMEOUT_SEC", "120"))


def flash_usb_wait_seconds() -> int:
    return int(os.environ.get("LUCY_PIPELINE_FLASH_WAIT_SEC", "5"))


def flash_uptime_wait_seconds() -> int:
    return int(os.environ.get("LUCY_PIPELINE_FLASH_UPTIME_WAIT_SEC", "30"))
