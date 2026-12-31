import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ci_lucyd_e2e_test
from ci_lucyd_e2e_test import api_processes, leftovers, not_ready, still_up


def test_only_new_processes_of_the_workspace_are_leftovers():
    before = [(1, 0, r"D:\lucy\.pixi\python.exe smoke.py")]
    node = (7, 1, r"D:\Lucy\install\lib\lucy_api\lucy-api.exe")
    assert leftovers(before, [*before, node, (8, 1, r"C:\Windows\notepad.exe")], "D:/lucy") == [node]


def test_a_unit_is_ready_only_when_active_without_a_pending_job():
    units = [
        {"name": "a", "state": "active"},
        {"name": "b", "state": "active", "job": "restart"},
        {"name": "c", "state": "failed"},
    ]
    assert not_ready(units, ["a", "b", "c", "d"]) == {
        "b": "active, restart pending", "c": "failed", "d": "unknown",
    }


def test_a_robot_is_stopped_once_none_of_its_own_units_runs_or_waits():
    units = [
        {"name": "core.api@arm", "state": "deactivating"},
        {"name": "core.rsp@arm", "state": "inactive", "job": "start"},
        {"name": "core.config@arm", "state": "inactive"},
        {"name": "core.api@car", "state": "active"},
        {"name": "control_panel.dev", "state": "active"},
    ]
    assert still_up(units, "arm") == ["core.api@arm", "core.rsp@arm"]


def test_the_api_is_told_apart_from_what_starts_it(monkeypatch):
    monkeypatch.setattr(ci_lucyd_e2e_test, "ROOT", r"D:\Lucy")
    assert api_processes([
        (1, 0, r"D:\Lucy\.pixi\envs\full\python.exe ros2 run lucy_api lucy-api"),
        (2, 1, r"D:\Lucy\install\lib\lucy_api\lucy-api.exe"),
        (3, 0, r"D:\other\install\lib\lucy_api\lucy-api.exe"),
    ]) == {2}
