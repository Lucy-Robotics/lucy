import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = "C:\\lucy_ws"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def orphans():
    return _load("orphan_nodes")


def test_only_workspace_nodes_whose_parent_died_are_reaped(orphans):
    processes = [
        (10, 1, "pixi run lucyd"),
        (11, 10, f"python {WORKSPACE}\\scripts\\ci_lucyd_e2e_test.py"),
        (20, 999, f"{WORKSPACE}\\install\\lib\\lucy_api\\lucy-api.exe"),
        (21, 998, f"{WORKSPACE}\\install\\lib\\lucy_config_pipeline\\client_registry_node.exe"),
        (22, 11, f"{WORKSPACE}\\install\\lib\\lucy_config_pipeline\\config_pipeline_node.exe"),
        (23, 997, f"python {WORKSPACE}\\scripts\\some_tool.py"),
        (24, 996, "C:\\other_ws\\install\\lib\\pkg\\node.exe"),
    ]
    assert orphans.orphaned_node_pids(processes, WORKSPACE) == [20, 21]


def test_workspace_path_matches_regardless_of_case_and_slashes(orphans):
    assert orphans.runs_workspace_node("c:/LUCY_WS/install/lib/pkg/node.exe", WORKSPACE)
