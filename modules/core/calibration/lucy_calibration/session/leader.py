"""Calibrating the teleoperation leader arm: its port, and where its calibration goes."""

from __future__ import annotations

import json

from lucy_config_store.store.yaml_io import atomic_write_text

from .constants import FOLLOWER
from .constants import IDLE
from .constants import LEADER
from .constants import SessionError
from ..firmware_client import FirmwareUnreachable
from ..identity import valid_serial

LEADER_PRESET_PREFIX = "so101_leader"


class SessionLeaderMixin:

    def _assign_leader(self, serial: str) -> None:
        self._need_phase(IDLE)
        if not valid_serial(serial):
            raise SessionError("bad_serial", "Not a usable adapter serial.")
        self._store.assign_leader(serial)

    def _open_leader(self) -> None:
        leader = self._store.leader_adapter()
        if not valid_serial(leader):
            raise SessionError("no_leader", "Choose the leader arm's port first.")
        self._call(self._call_firmware(self._backend.select, leader))

    def _reopen_follower(self) -> None:
        follower = self._store.selected_adapter()
        if not valid_serial(follower):
            return
        try:
            self._backend.select(follower)
        except FirmwareUnreachable:
            pass

    def _save_leader(self, calibration: dict) -> None:
        atomic_write_text(
            self._store.lerobot_json_path(f"{LEADER_PRESET_PREFIX}_{self._serial}"),
            json.dumps(calibration, indent=4) + "\n",
        )
        self._end("Leader arm calibrated.")

    def _leave_role(self) -> None:
        if self._role == LEADER:
            self._reopen_follower()
        self._role = FOLLOWER
