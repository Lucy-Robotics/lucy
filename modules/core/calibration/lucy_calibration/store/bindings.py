"""Which preset each USB adapter last activated, and which adapter is selected."""

from __future__ import annotations

from datetime import datetime

import yaml

from .yaml_io import atomic_write_text
from .yaml_io import read_mapping


class ConfigStoreBindingsMixin:
    def read_bindings(self) -> dict:
        """Which preset each USB adapter last activated, plus any chosen adapter."""
        return read_mapping(self.bindings_yaml)

    def _write_bindings(self, bindings: dict) -> None:
        self.ensure_layout()
        atomic_write_text(self.bindings_yaml, yaml.safe_dump(bindings, sort_keys=True))

    def bound_config(self, adapter_serial: str) -> str:
        """Return the preset last activated for this adapter, or ''."""
        adapters = self.read_bindings().get("adapters") or {}
        entry = adapters.get(adapter_serial) or {}
        return str(entry.get("config_name") or "")

    def bind_adapter(self, adapter_serial: str, config_name: str) -> None:
        bindings = self.read_bindings()
        bindings.setdefault("adapters", {})[adapter_serial] = {
            "config_name": config_name,
            "activated_at": f"{datetime.utcnow().isoformat()}Z",
        }
        self._write_bindings(bindings)

    def bound_adapters(self) -> list[str]:
        return list(self.read_bindings().get("adapters") or {})

    def selected_adapter(self) -> str:
        """Return the adapter chosen when several are connected, or ''."""
        return str(self.read_bindings().get("selected_adapter") or "")

    def select_adapter(self, adapter_serial: str) -> None:
        bindings = self.read_bindings()
        bindings["selected_adapter"] = adapter_serial
        if bindings.get("leader_adapter") == adapter_serial:
            del bindings["leader_adapter"]
        self._write_bindings(bindings)

    def leader_adapter(self) -> str:
        return str(self.read_bindings().get("leader_adapter") or "")

    def assign_leader(self, adapter_serial: str) -> None:
        bindings = self.read_bindings()
        bindings["leader_adapter"] = adapter_serial
        if bindings.get("selected_adapter") == adapter_serial:
            del bindings["selected_adapter"]
        self._write_bindings(bindings)
