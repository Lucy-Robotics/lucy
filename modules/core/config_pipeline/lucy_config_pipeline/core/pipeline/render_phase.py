from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import tempfile

from .backend_stack import backends_to_run
from .backend_stack import run_backend_stack
from .generate_phase import generate_firmware
from .generate_phase import install_firmware_outputs
from .models import PipelinePaths
from .request import PipelineRequest


def render_outputs(
    request: PipelineRequest,
    paths: PipelinePaths,
    *,
    active_backend: str | None,
    data: dict,
    config_yaml: str,
    boards_set: set[str] | None,
    builds_firmware: bool,
    progress: Callable[..., None],
    cancelled: Callable[[], bool],
) -> None:
    with tempfile.TemporaryDirectory(prefix="lucy_config_pipeline_") as tmp:
        out_dir = Path(tmp)
        progress(
            phase="generate",
            progress=0.3,
            detail=(
                "rendering simulation ros2_control"
                if request.simulation_only
                else "rendering ros2_control"
            ),
        )
        for backend in backends_to_run(
            request, active_backend, builds_firmware=builds_firmware
        ):
            run_backend_stack(
                backend,
                paths,
                config_yaml=config_yaml,
                work_dir=out_dir / "backends" / backend,
                updates_cache=request.reloads,
                cancelled=cancelled,
            )

        if not request.simulation_only:
            progress(phase="generate", progress=0.7, detail="rendering firmware")
            generate_firmware(
                paths,
                out_dir=out_dir,
                config_yaml=config_yaml,
                boards_filter=boards_set,
            )
            if builds_firmware:
                install_firmware_outputs(paths, out_dir, data)
