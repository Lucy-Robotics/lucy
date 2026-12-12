import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import firmware_setup  # noqa: E402


def test_stable_installs_with_the_minimal_profile_and_without_docs(monkeypatch):
    calls = []
    monkeypatch.setattr(
        firmware_setup.subprocess, "run", lambda args, **_: calls.append(args[1:])
    )
    firmware_setup.use_minimal_toolchain()
    assert calls == [
        ["set", "profile", "minimal"],
        ["default", "stable"],
        ["component", "remove", "rust-docs"],
    ]
