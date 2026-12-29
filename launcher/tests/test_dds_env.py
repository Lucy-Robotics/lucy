import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "dds_env.sh"

posix_only = pytest.mark.skipif(
    os.name == "nt",
    reason="dds_env.sh needs bash and env; Windows pins Cyclone DDS in pixi.toml",
)


PROBE = (
    "source scripts/dds_env.sh; "
    "echo \"range=${ROS_AUTOMATIC_DISCOVERY_RANGE-}\"; "
    "echo \"peers=${ROS_STATIC_PEERS-}\"; "
    "echo \"localhost_only=${ROS_LOCALHOST_ONLY-}\"; "
    "echo \"cyclone=${CYCLONEDDS_URI:+set}\""
)

CLEARED = ("CYCLONEDDS_URI", "LUCY_DDS_LOCALHOST", "LUCY_DDS_PEERS",
           "LUCY_DDS_RANGE", "LUCY_DDS_INTERFACE", "ROS_STATIC_PEERS",
           "ROS_AUTOMATIC_DISCOVERY_RANGE", "ROS_LOCALHOST_ONLY")


def _source(**overrides):
    """Source dds_env.sh with a clean slate plus overrides; return its exports."""
    cmd = ["env"] + [f"-u{name}" for name in CLEARED]
    cmd += [f"{k}={v}" for k, v in overrides.items()]
    cmd += ["bash", "-c", PROBE]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return dict(line.split("=", 1) for line in out.strip().splitlines())


@posix_only
def test_discovery_is_scoped_to_localhost_by_default():
    assert _source()["range"] == "LOCALHOST"


@posix_only
def test_static_peers_are_additive_to_localhost():
    got = _source(LUCY_DDS_PEERS="hostA, hostB")
    assert got["peers"] == "hostA;hostB", "rcl splits ROS_STATIC_PEERS on ';'"
    assert got["range"] == "LOCALHOST"


@posix_only
def test_subnet_discovery_remains_available():
    assert _source(LUCY_DDS_LOCALHOST="0")["range"] == "SUBNET"


@posix_only
@pytest.mark.parametrize("value", ["OFF", "SUBNET", "SYSTEM_DEFAULT"])
def test_range_can_be_set_verbatim(value):
    assert _source(LUCY_DDS_RANGE=value)["range"] == value


@posix_only
def test_localhost_only_is_never_set():
    # Deprecated, and it takes precedence over the range set here.
    for overrides in ({}, {"LUCY_DDS_LOCALHOST": "0"}, {"LUCY_DDS_PEERS": "hostA"}):
        assert _source(**overrides)["localhost_only"] == ""


def test_windows_pins_cyclone_to_loopback_for_every_pixi_process():
    pixi = (ROOT.parent / "pixi.toml").read_text()
    windows = pixi[pixi.index("[target.win.activation]"):]
    windows = windows[:windows.index("\n[", 1)]
    assert 'RMW_IMPLEMENTATION = "rmw_cyclonedds_cpp"' in windows
    assert '<NetworkInterface address="127.0.0.1" multicast="true"/>' in windows


@posix_only
def test_explicit_cyclone_config_is_left_alone():
    cmd = ["env"] + [f"-u{n}" for n in CLEARED if n != "CYCLONEDDS_URI"]
    cmd += ["CYCLONEDDS_URI=<CycloneDDS/>", "bash", "-c",
            "source scripts/dds_env.sh; echo \"$CYCLONEDDS_URI\""]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert out.strip() == "<CycloneDDS/>"
