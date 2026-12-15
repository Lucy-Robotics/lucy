import sys

from lucy_calibration.firmware_link import unix
import pytest


@pytest.mark.skipif(sys.platform == "win32", reason="Unix sockets only")
def test_channel_follows_the_runtime_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert unix.channel_path("so_arm") == tmp_path / "lucy" / "so_arm.sock"
