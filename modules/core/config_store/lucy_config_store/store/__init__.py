"""Where calibration presets, bindings and session state live on disk."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from threading import Lock

from .active_meta import ConfigStoreActiveMetaMixin
from .bindings import ConfigStoreBindingsMixin
from .journal import ConfigStoreJournalMixin
from .model_choices import ConfigStoreModelChoicesMixin
from .paths import ConfigStorePathsMixin
from .presets import ConfigStorePresetsMixin

__all__ = ["ConfigStore"]


@dataclass(frozen=True)
class ConfigStore(
    ConfigStorePathsMixin,
    ConfigStoreActiveMetaMixin,
    ConfigStoreBindingsMixin,
    ConfigStoreJournalMixin,
    ConfigStoreModelChoicesMixin,
    ConfigStorePresetsMixin,
):
    config_dir: Path
    defaults_dir: Path | None = None
    # Held by a run that applies the active preset: no other preset is activated meanwhile.
    apply_lock: Lock = field(
        default_factory=Lock, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "config_dir", self.config_dir.resolve())
        object.__setattr__(
            self, "defaults_dir", (self.defaults_dir or self.config_dir).resolve()
        )
