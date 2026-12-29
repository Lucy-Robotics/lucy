import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci_lucyd_smoke import leftovers, not_ready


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
