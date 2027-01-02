from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from contextlib import ExitStack
from contextlib import nullcontext

from lucy_config_generator.file_lock import firmware_lock
from lucy_config_generator.file_lock import LockBusy
from lucy_config_generator.uncalibrated import require_firmware_limits
from lucy_config_generator.uncalibrated import UncalibratedError
from lucy_config_store.config_lock import configuration_lock
from lucy_config_store.store import ConfigStore

from .build import build_failed_lines
from .build import run_build_phase
from .config_resolution import resolve_config
from .flash import flash_picotool_timeout_seconds
from .flash import flash_uptime_wait_seconds
from .flash import flash_usb_wait_seconds
from .flash import run_flash_phase
from .flash_report import FlashReport
from .frozen_config import require_unchanged
from .models import PipelinePaths
from .render_phase import render_outputs
from .request import PipelineAbort
from .request import PipelineCancelled
from .request import PipelineRequest
from .request import PipelineResult
from .selection import all_selected_serials_empty
from .selection import board_build_plan
from .selection import boards_with_serial
from .selection import is_mega_board
from .selection import resolve_firmware_paths
from .selection import select_boards_to_process
from .selection import skip_mcu_reason
from ..error_format import format_error_lines
from ..validation import urdf_crosscheck
from ..validation import validate_schema


def run_pipeline(
    request: PipelineRequest,
    *,
    paths: PipelinePaths,
    config_store: ConfigStore,
    progress: Callable[..., None],
    reload: Callable[[], tuple[bool, str]] | None,
    wait_uptime: Callable[[str, float], bool] | None,
    build_timeout_seconds: int,
    log_error: Callable[[str], None],
    cancelled: Callable[[], bool] = lambda: False,
    active_backend: str | None = None,
) -> PipelineResult:
    result = PipelineResult(config_name=config_store.get_active_name())
    config_lock = (
        configuration_lock(paths.config_dir) if request.reloads else nullcontext()
    )
    try:
        with config_lock, ExitStack() as run_locks:
            _run(
                request,
                result,
                paths=paths,
                config_store=config_store,
                progress=progress,
                reload=reload,
                wait_uptime=wait_uptime,
                build_timeout_seconds=build_timeout_seconds,
                log_error=log_error,
                cancelled=cancelled,
                locks=run_locks,
                active_backend=active_backend,
            )
    except PipelineAbort as abort:
        result.errors.extend(abort.errors)
        result.message = abort.message
        result.cancelled = isinstance(abort, PipelineCancelled)
        if result.cancelled and result.boards_flashed:
            flashed = ", ".join(result.boards_flashed)
            result.message += f", boards already flashed: {flashed}"
    except LockBusy as busy:
        result.errors.extend(format_error_lines([str(busy)]))
        result.message = str(busy)
    except Exception as e:  # pragma: no cover - top-level action guard
        lines = [line for line in str(e).splitlines() if line.strip()]
        raw = lines if lines else [str(e)]
        result.errors.extend(format_error_lines(raw))
        result.message = f"pipeline failed: {e}"
    return result


def _run(
    request: PipelineRequest,
    result: PipelineResult,
    *,
    paths: PipelinePaths,
    config_store: ConfigStore,
    progress: Callable[..., None],
    reload: Callable[[], tuple[bool, str]] | None,
    wait_uptime: Callable[[str, float], bool] | None,
    build_timeout_seconds: int,
    log_error: Callable[[str], None],
    cancelled: Callable[[], bool],
    locks: ExitStack,
    active_backend: str | None,
) -> None:
    def start(phase: str) -> None:
        if cancelled():
            raise PipelineCancelled(f"before {phase}", [])

    _refuse_contradiction(request)
    start("validate")
    config = resolve_config(request, config_store, paths.robot_root)
    result.config_name = config.name

    data = _validated(config.text, paths, progress)
    boards = select_boards_to_process(data, list(request.boards_to_flash))
    boards_set = set(boards) if boards else None

    if not request.simulation_only:
        _require_calibration(data, boards_set)
    plan_boards = [b for b, _ in board_build_plan(data, boards)]

    writes_firmware = not (request.dry_run or request.simulation_only)
    skips_firmware = writes_firmware and all_selected_serials_empty(data, boards)
    builds_firmware = writes_firmware and not skips_firmware

    def check_unchanged() -> None:
        require_unchanged(
            config,
            lambda: resolve_config(PipelineRequest(), config_store, paths.robot_root),
            result.boards_flashed,
        )

    start("generate")
    note = ""
    # A flashed Mega is kept off its port until the run ends: hold the sources as long,
    # or another flash of that board could start and lose its port marker to this run.
    flashes_mega = not request.build_only and any(
        is_mega_board(data["boards"][b]) for b in boards_with_serial(data, boards)
    )
    with ExitStack() as until_flashed:
        (locks if flashes_mega else until_flashed).enter_context(
            _firmware_sources(data, paths, plan_boards, needed=builds_firmware)
        )
        render_outputs(
            request,
            paths,
            active_backend=active_backend,
            data=data,
            config_yaml=config.text,
            boards_set=boards_set,
            builds_firmware=builds_firmware,
            progress=progress,
            cancelled=cancelled,
        )
        if skips_firmware:
            note = _skip_firmware(request, data, boards, plan_boards, progress)
        if builds_firmware:
            start("build")
            _build(
                data,
                (
                    plan_boards
                    if request.build_only
                    else boards_with_serial(data, boards)
                ),
                workspace_src=paths.workspace_src,
                artifact_dir=paths.firmware_dir,
                timeout_seconds=build_timeout_seconds,
                feedback=progress,
                log_error=log_error,
                cancelled=cancelled,
            )
        if builds_firmware and not request.build_only:
            start("flash")
            _flash(
                data,
                boards,
                result,
                config_store,
                check_unchanged,
                workspace_src=paths.workspace_src,
                artifact_dir=paths.firmware_dir,
                wait_uptime=wait_uptime,
                feedback=progress,
                log_error=log_error,
                locks=locks,
                cancelled=cancelled,
            )
            note = _unflashed_note(plan_boards, result.boards_flashed)

    if request.reloads and reload is not None:
        start("reload")

        def reload_applied() -> tuple[bool, str]:
            progress(
                phase="reload",
                progress=0.0,
                detail="checking the active configuration",
            )
            check_unchanged()
            return reload()

        _reload(result, reload_applied, cancelled)

    result.success = True
    result.message = f"pipeline completed{note}"


def _refuse_contradiction(request: PipelineRequest) -> None:
    if request.build_only and request.simulation_only and not request.dry_run:
        refusal = "build_only and simulation_only cannot be combined"
        raise PipelineAbort(refusal, format_error_lines([refusal]))


def _validated(
    config_text: str, paths: PipelinePaths, progress: Callable[..., None]
) -> dict:
    progress(phase="validate", progress=0.1, detail="schema validation")
    data = validate_schema(config_text)
    for path in (paths.urdf_xacro, paths.base_path):
        if not path.exists():
            raise FileNotFoundError(path)
    progress(phase="validate", progress=0.6, detail="urdf cross-check")
    report = urdf_crosscheck(data, paths.urdf_xacro, paths.base_path)
    if report.errors:
        raise PipelineAbort("validation failed", format_error_lines(report.errors))
    return data


def _require_calibration(data: dict, boards: set[str] | None) -> None:
    try:
        require_firmware_limits(data, sorted(boards or (data.get("boards") or {})))
    except UncalibratedError as exc:
        raise PipelineAbort(
            "calibration requise", format_error_lines([str(exc)])
        ) from exc


def _skip_firmware(
    request: PipelineRequest,
    data: dict,
    boards: set[str] | None,
    plan_boards: list[str],
    progress: Callable[..., None],
) -> str:
    reason = skip_mcu_reason(data, boards)
    progress(phase="build", progress=0.85, detail=f"skip build: {reason}")
    progress(phase="flash", progress=0.9, detail=f"skip flash: {reason}")
    skipped = "build" if request.build_only else "build and flash"
    return f", {skipped} skipped for {', '.join(plan_boards)}: {reason}"


def _unflashed_note(plan_boards: list[str], flashed: list[str]) -> str:
    skipped = ", ".join(b for b in plan_boards if b not in flashed)
    return f", not flashed without a serial_id: {skipped}" if skipped else ""


def _firmware_sources(
    data: dict, paths: PipelinePaths, plan_boards: list[str], *, needed: bool
) -> AbstractContextManager[None]:
    if not needed:
        return nullcontext()
    try:
        source_dir = resolve_firmware_paths(data, paths.workspace_src).source_dir
        if not source_dir.is_dir():
            raise FileNotFoundError(source_dir)
    except (OSError, ValueError) as exc:
        raise _build_failure(plan_boards, exc) from exc
    return firmware_lock(source_dir)


def _build_failure(boards: list[str], exc: Exception) -> PipelineAbort:
    return PipelineAbort(
        f"build failed: {exc}",
        [*build_failed_lines(boards), *format_error_lines([str(exc)])],
    )


def _build(data: dict, boards: list[str], **options) -> None:
    try:
        failed = run_build_phase(data=data, selected_boards=set(boards), **options)
    except PipelineCancelled:
        raise
    except Exception as exc:
        raise _build_failure(boards, exc) from exc
    if failed:
        raise PipelineAbort("build failed", build_failed_lines(failed))


def _flash(
    data: dict,
    boards: set[str] | None,
    result: PipelineResult,
    config_store: ConfigStore,
    check_unchanged: Callable[[], None],
    **options,
) -> None:
    check_unchanged()
    report = FlashReport(boards_with_serial(data, boards), result.boards_flashed)
    try:
        run_flash_phase(
            data=data,
            selected_boards=boards,
            picotool_timeout_seconds=flash_picotool_timeout_seconds(),
            usb_wait_seconds=flash_usb_wait_seconds(),
            uptime_wait_seconds=flash_uptime_wait_seconds(),
            before_write=config_store.clear_flashed_preset_unlocked,
            on_confirmed=report.confirmed.append,
            on_failed=report.failures.__setitem__,
            **options,
        )
    except PipelineCancelled as cancel:
        cancel.errors.extend(format_error_lines(report.failure_lines()))
        raise
    except Exception as exc:
        lines = [str(exc), *report.failure_lines(), *report.unanswered_lines()]
        raise PipelineAbort(
            f"flash interrupted: {exc}", format_error_lines(lines)
        ) from exc
    lines = [*report.failure_lines(), *report.unanswered_lines()]
    if lines:
        raise PipelineAbort(report.summary(), format_error_lines(lines))
    if set(boards_with_serial(data, None)) <= set(report.confirmed):
        check_unchanged()
        config_store.record_flashed_preset_unlocked(result.config_name)


def _reload(
    result: PipelineResult,
    reload: Callable[[], tuple[bool, str]],
    cancelled: Callable[[], bool],
) -> None:
    try:
        ok, message = reload()
    except Exception as exc:
        ok, message = False, str(exc)
    if ok:
        return
    errors = format_error_lines([message])
    if cancelled():
        raise PipelineCancelled("during reload", errors)
    if result.boards_flashed:
        flashed = ", ".join(result.boards_flashed)
        message = f"flash done for {flashed}, but the reload failed: {message}"
    raise PipelineAbort(message, errors)
