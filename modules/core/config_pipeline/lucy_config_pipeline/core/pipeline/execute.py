from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack

from lucy_config_generator.effective_config import content_digest
from lucy_config_generator.effective_config import EffectiveConfig
from lucy_config_generator.uncalibrated import require_firmware_limits
from lucy_config_generator.uncalibrated import UncalibratedError
from lucy_config_store.store import ConfigStore

from .build import build_failed_lines
from .build import run_build_phase
from .config_resolution import resolve_config
from .flash import flash_picotool_timeout_seconds
from .flash import flash_uptime_wait_seconds
from .flash import flash_usb_wait_seconds
from .flash import run_flash_phase
from .flash_report import FlashReport
from .models import PipelinePaths
from .render_phase import render_outputs
from .request import PipelineAbort
from .request import PipelineCancelled
from .request import PipelineRequest
from .request import PipelineResult
from .selection import all_selected_serials_empty
from .selection import board_build_plan
from .selection import boards_with_serial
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
) -> PipelineResult:
    result = PipelineResult(config_name=config_store.get_active_name())
    locks = ExitStack()
    try:
        if request.reloads:
            locks.enter_context(config_store.apply_lock)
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
            locks=locks,
        )
    except PipelineAbort as abort:
        result.errors.extend(abort.errors)
        result.message = abort.message
        result.cancelled = isinstance(abort, PipelineCancelled)
        if result.cancelled and result.boards_flashed:
            flashed = ", ".join(result.boards_flashed)
            result.message += f", boards already flashed: {flashed}"
    except Exception as e:  # pragma: no cover - top-level action guard
        lines = [line for line in str(e).splitlines() if line.strip()]
        raw = lines if lines else [str(e)]
        result.errors.extend(format_error_lines(raw))
        result.message = f"pipeline failed: {e}"
    finally:
        locks.close()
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
) -> None:
    def start(phase: str) -> None:
        if cancelled():
            raise PipelineCancelled(f"before {phase}", [])

    if request.build_only and request.simulation_only and not request.dry_run:
        refusal = "build_only and simulation_only cannot be combined"
        raise PipelineAbort(refusal, format_error_lines([refusal]))

    start("validate")
    config = resolve_config(request, config_store, paths.robot_root)
    result.config_name = config.name

    progress(phase="validate", progress=0.1, detail="schema validation")
    data = validate_schema(config.text)

    for path in (paths.urdf_xacro, paths.base_path):
        if not path.exists():
            raise FileNotFoundError(path)

    progress(phase="validate", progress=0.6, detail="urdf cross-check")
    report = urdf_crosscheck(data, paths.urdf_xacro, paths.base_path)
    if report.errors:
        raise PipelineAbort("validation failed", format_error_lines(report.errors))

    boards = select_boards_to_process(data, list(request.boards_to_flash))
    boards_set = set(boards) if boards else None

    if not request.simulation_only:
        try:
            require_firmware_limits(
                data, sorted(boards_set or (data.get("boards") or {}))
            )
        except UncalibratedError as exc:
            raise PipelineAbort(
                "calibration requise", format_error_lines([str(exc)])
            ) from exc
    plan_boards = [b for b, _ in board_build_plan(data, boards)]

    start("generate")
    render_outputs(
        request,
        paths,
        data=data,
        config_yaml=config.text,
        boards_set=boards_set,
        progress=progress,
    )

    note = ""
    if request.dry_run or request.simulation_only:
        pass
    elif all_selected_serials_empty(data, boards):
        reason = skip_mcu_reason(data, boards)
        progress(phase="build", progress=0.85, detail=f"skip build: {reason}")
        progress(phase="flash", progress=0.9, detail=f"skip flash: {reason}")
        skipped = "build" if request.build_only else "build and flash"
        note = f", {skipped} skipped for {', '.join(plan_boards)}: {reason}"
    else:
        start("build")
        _build(
            data,
            plan_boards if request.build_only else boards_with_serial(data, boards),
            workspace_src=paths.workspace_src,
            artifact_dir=paths.firmware_dir,
            timeout_seconds=build_timeout_seconds,
            feedback=progress,
            log_error=log_error,
            cancelled=cancelled,
        )
        if not request.build_only:
            start("flash")
            _flash(
                data,
                boards,
                result,
                config_store,
                workspace_src=paths.workspace_src,
                artifact_dir=paths.firmware_dir,
                wait_uptime=wait_uptime,
                feedback=progress,
                log_error=log_error,
                locks=locks,
                cancelled=cancelled,
            )
            skipped = ", ".join(
                b for b in plan_boards if b not in result.boards_flashed
            )
            note = f", not flashed without a serial_id: {skipped}" if skipped else ""

    if request.reloads and reload is not None:
        start("reload")

        def reload_applied() -> tuple[bool, str]:
            progress(
                phase="reload",
                progress=0.0,
                detail="checking the active configuration",
            )
            _require_still_active(config, config_store, paths)
            return reload()

        _reload(result, reload_applied, cancelled)

    result.success = True
    result.message = f"pipeline completed{note}"


def _build(data: dict, boards: list[str], **options) -> None:
    try:
        failed = run_build_phase(data=data, selected_boards=set(boards), **options)
    except PipelineCancelled:
        raise
    except Exception as exc:
        raise PipelineAbort(
            f"build failed: {exc}",
            [*build_failed_lines(boards), *format_error_lines([str(exc)])],
        ) from exc
    if failed:
        raise PipelineAbort("build failed", build_failed_lines(failed))


def _flash(
    data: dict,
    boards: set[str] | None,
    result: PipelineResult,
    config_store: ConfigStore,
    **options,
) -> None:
    report = FlashReport(boards_with_serial(data, boards), result.boards_flashed)
    try:
        run_flash_phase(
            data=data,
            selected_boards=boards,
            picotool_timeout_seconds=flash_picotool_timeout_seconds(),
            usb_wait_seconds=flash_usb_wait_seconds(),
            uptime_wait_seconds=flash_uptime_wait_seconds(),
            before_write=config_store.clear_flashed_preset,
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
        config_store.record_flashed_preset(result.config_name)


def _require_still_active(
    config: EffectiveConfig, config_store: ConfigStore, paths: PipelinePaths
) -> None:
    """Refuse to reload when active.yaml, which the restarted stack reads, changed since."""
    active = resolve_config(PipelineRequest(), config_store, paths.robot_root)
    if content_digest(active.text) != content_digest(config.text):
        message = (
            f"the active configuration changed while {config.name!r} was applied: "
            "activate and apply the preset you want again"
        )
        raise PipelineAbort(message, format_error_lines([message]))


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
