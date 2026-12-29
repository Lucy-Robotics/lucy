"""Reading, writing, activating and deleting the named presets in a config store."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil

from lucy_config_generator.definition import DEFINITION_KEY
from lucy_config_generator.definition import META_KEY
from lucy_config_generator.definition import with_actuator_models_of
from lucy_config_generator.fitted_actuators import FITTED_ACTUATORS_KEY
from lucy_config_generator.root_blocks import read_root_block
from lucy_config_generator.root_blocks import strip_root_block
from lucy_config_store.config_lock import configuration_lock
from lucy_config_store.seeding import DEFAULT_PRESET
from lucy_config_store.seeding import with_meta
import yaml

from .yaml_io import atomic_write_text


def _calibration_block(text: str) -> dict:
    try:
        data = yaml.safe_load(text)
    except (ValueError, yaml.YAMLError):
        return {}
    block = data.get("calibration") if isinstance(data, dict) else None
    return block if isinstance(block, dict) else {}


class ConfigStorePresetsMixin:
    def list_configs(self) -> list[str]:
        self.ensure_layout()
        return sorted(p.stem for p in self.named_dir.glob("*.yaml"))

    def read_named_yaml(self, config_name: str) -> str:
        path = self._named_path(config_name)
        if not path.is_file():
            raise FileNotFoundError(path)
        return self.with_actuator_models(path.read_text(encoding="utf-8"))

    def read_active_yaml(self) -> str:
        if not self.active_yaml.is_file():
            raise FileNotFoundError(self.active_yaml)
        return self.with_actuator_models(self.active_yaml.read_text(encoding="utf-8"))

    def with_actuator_models(self, text: str) -> str:
        default = self._named_path("default")
        definition = default.read_text(encoding="utf-8") if default.is_file() else ""
        return with_actuator_models_of(definition, text)

    def write_named_yaml(self, config_name: str, config_yaml: str) -> Path:
        if not self._is_default_preset(config_name):
            return self._write_named_yaml_unlocked(config_name, config_yaml)
        with configuration_lock(self.config_dir):
            return self._write_named_yaml_unlocked(config_name, config_yaml)

    def save_and_activate(self, config_name: str, config_yaml: str) -> str:
        with configuration_lock(self.config_dir):
            self._write_named_yaml_unlocked(config_name, config_yaml)
            return self._activate_unlocked(config_name)

    def _is_default_preset(self, config_name: str) -> bool:
        path, default = self._named_path(config_name), self._named_path(DEFAULT_PRESET)
        if path == default:
            return True
        return path.exists() and default.exists() and path.samefile(default)

    def _write_named_yaml_unlocked(self, config_name: str, config_yaml: str) -> Path:
        self.ensure_layout()
        path = self._named_path(config_name)
        if self._is_default_preset(config_name) and read_root_block(
            config_yaml, FITTED_ACTUATORS_KEY
        ):
            raise ValueError(
                f"{FITTED_ACTUATORS_KEY}: the default preset keeps the models of the "
                "robot, save under another name"
            )
        atomic_write_text(path, strip_root_block(config_yaml, META_KEY))
        return path

    def current_definition_hash(self) -> str:
        for path in (self._named_path("default"), self.active_yaml):
            if path.is_file():
                stamp = read_root_block(
                    path.read_text(encoding="utf-8"), DEFINITION_KEY
                )
                if stamp.get("hash"):
                    return str(stamp["hash"])
        return ""

    def read_calibration_block(self, config_name: str) -> dict:
        """Return the preset's ``calibration:`` block, empty if it has none or can't be read."""
        try:
            text = self.read_named_yaml(config_name)
        except OSError:
            return {}
        return _calibration_block(text)

    def activate(self, config_name: str) -> str:
        with configuration_lock(self.config_dir):
            return self._activate_unlocked(config_name)

    def _activate_unlocked(self, config_name: str) -> str:
        self.ensure_layout()
        src = self._named_path(config_name)
        if not src.is_file():
            raise FileNotFoundError(src)
        text = src.read_text(encoding="utf-8")
        current = self.current_definition_hash()
        made_from = str(read_root_block(text, DEFINITION_KEY).get("hash") or "")
        if current and made_from != current:
            raise ValueError(
                f"preset {config_name!r} was made for another version of the robot "
                "definition; calibrate again from the default preset"
            )

        meta = self.read_active_meta()
        backup_name = ""
        if self.active_yaml.is_file():
            old = str(meta.get("name", "")).strip() or "default"
            ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_name = f"{ts}_{old}"
            shutil.copy2(self.active_yaml, self.backups_dir / f"{backup_name}.yaml")

        meta["name"] = config_name
        meta["activated_at"] = f"{datetime.utcnow().isoformat()}Z"
        atomic_write_text(self.active_yaml, with_meta(text, meta))

        adapter_serial = str(_calibration_block(text).get("adapter_serial") or "")
        if adapter_serial:
            self.bind_adapter(adapter_serial, config_name)
        return backup_name

    def delete(self, config_name: str) -> None:
        with configuration_lock(self.config_dir):
            self._delete_unlocked(config_name)

    def _delete_unlocked(self, config_name: str) -> None:
        active = self.get_active_name()
        if config_name in {"default", active}:
            raise ValueError("cannot delete default or active config")
        path = self._named_path(config_name)
        if not path.is_file():
            raise FileNotFoundError(path)
        path.unlink()
        self.lerobot_json_path(config_name).unlink(missing_ok=True)
