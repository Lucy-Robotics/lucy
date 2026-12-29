# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.definition import active_source
from lucy_config_generator.definition import META_KEY
from lucy_config_generator.definition import read_definition
from lucy_config_generator.definition import with_actuator_models_of
from lucy_config_generator.effective_config import content_digest
from lucy_config_generator.effective_config import EffectiveConfig
from lucy_config_generator.root_blocks import read_root_block
from lucy_config_store.store import ConfigStore

from .request import PipelineAbort
from .request import PipelineRequest
from ..error_format import format_error_lines

OUTDATED = (
    "the active configuration does not match the current robot definition: restart "
    "the configuration service so it starts again from the new definition, then "
    "calibrate again if needed"
)


def resolve_config(
    request: PipelineRequest, store: ConfigStore, robot_root: Path
) -> EffectiveConfig:
    definition = read_definition(robot_root)
    if request.mapping_file and not request.reloads:
        name, text = _read_requested(store, request.mapping_file)
        return EffectiveConfig(name, _with_models(store, definition, text))

    active_text = store.active_yaml.read_text(encoding="utf-8")
    name = str(read_root_block(active_text, META_KEY).get("name", "")).strip()
    source = active_source(active_text, definition)
    if source is None:
        if request.reloads:
            raise _refusal(OUTDATED)
        source = active_text
    if not request.reloads:
        source = _with_models(store, definition, source)
    active = EffectiveConfig(name or "default", source)
    if request.mapping_file:
        _require_active(
            store, definition, request.mapping_file, active.name, active_text
        )
    return active


def _is_path(mapping_file: str) -> bool:
    return mapping_file.endswith(".yaml") and Path(mapping_file).is_file()


def _read_requested(store: ConfigStore, mapping_file: str) -> tuple[str, str]:
    if _is_path(mapping_file):
        path = Path(mapping_file)
        return path.stem, path.read_text(encoding="utf-8")
    if mapping_file not in store.list_configs():
        raise FileNotFoundError(f"no preset named {mapping_file!r}")
    path = store.named_dir / f"{mapping_file}.yaml"
    return mapping_file, path.read_text(encoding="utf-8")


def _with_models(store: ConfigStore, definition: str | None, text: str) -> str:
    default = store.named_dir / "default.yaml"
    if definition is None and default.is_file():
        definition = default.read_text(encoding="utf-8")
    return with_actuator_models_of(definition or "", text)


def _require_active(
    store: ConfigStore,
    definition: str | None,
    mapping_file: str,
    active_name: str,
    active_text: str,
) -> None:
    name, text = _read_requested(store, mapping_file)
    is_path = _is_path(mapping_file)
    if not is_path and name != active_name:
        raise _refusal(
            f"preset {name!r} is not active, {active_name!r} is: activate it again"
        )
    requested, active = (
        content_digest(_with_models(store, definition, t)) for t in (text, active_text)
    )
    if requested == active:
        return
    if is_path:
        raise _refusal(
            f"{mapping_file} differs from the active configuration: "
            "activate its preset again"
        )
    raise _refusal(
        f"preset {name!r} differs from the active configuration: activate it again"
    )


def _refusal(message: str) -> PipelineAbort:
    return PipelineAbort(message, format_error_lines([message]))
