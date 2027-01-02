"""Which plugged USB arm the panel offers, from a fake device list (no hardware required)."""

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

CORE = Path(__file__).resolve().parents[4] / "core"
sys.path[:0] = [
    str(Path(__file__).resolve().parents[1]),
    str(CORE / "config_generator"),
    str(CORE / "config_store"),
]

from lucy_config_store.store import ConfigStore  # noqa: E402
from usb_arm import ArmWatch  # noqa: E402


def adapter(serial, pid=0x55D3):
    return SimpleNamespace(device=f"/dev/{serial}", vid=0x1A86, pid=pid, serial_number=serial)


@pytest.fixture
def watch(tmp_path):
    store = ConfigStore(tmp_path)
    store.bind_adapter("FOLLOWER", "preset")
    store.bind_adapter("LEADER", "preset")
    store.assign_leader("LEADER")
    return ArmWatch(store)


@pytest.mark.parametrize(
    "plugged, arm",
    [
        ([], ""),
        ([adapter("OTHER", pid=0x7523)], ""),
        ([adapter("FOLLOWER")], "follower"),
        ([adapter("LEADER")], ""),
        ([adapter("NEW")], "unknown"),
        ([adapter("NEW"), adapter("FOLLOWER"), adapter("LEADER")], "follower"),
    ],
)
def test_an_arm_is_told_by_its_calibration_and_the_leader_is_left_out(watch, plugged, arm):
    assert watch.update(plugged, 1.0)["arm"] == arm


def test_the_follower_chosen_in_the_wizard_is_known_before_its_calibration(tmp_path):
    store = ConfigStore(tmp_path)
    store.select_adapter("CHOSEN")
    assert ArmWatch(store).update([adapter("CHOSEN")], 1.0)["arm"] == "follower"


def test_only_a_newly_plugged_arm_changes_the_plug_time(watch):
    follower, leader, new = adapter("FOLLOWER"), adapter("LEADER"), adapter("NEW")
    assert watch.update([follower], 1.0) == {"arm": "follower", "plugged_at": 1.0}
    assert watch.update([follower], 2.0)["plugged_at"] == 1.0
    assert watch.update([follower, leader], 3.0)["plugged_at"] == 1.0
    assert watch.update([follower, new], 4.0)["plugged_at"] == 4.0
    assert watch.update([follower], 5.0)["plugged_at"] == 4.0
    assert watch.update([], 6.0)["arm"] == ""
    assert watch.update([follower], 7.0) == {"arm": "follower", "plugged_at": 7.0}


def test_an_adapter_without_serial_is_unknown(watch):
    no_serial = SimpleNamespace(device="COM3", vid=0x1A86, pid=0x55D3, serial_number=None)
    assert watch.update([no_serial], 1.0)["arm"] == "unknown"
