import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rust_toolchain  # noqa: E402


def test_stable_installs_with_the_minimal_profile_and_without_docs(monkeypatch):
    calls = []
    monkeypatch.setattr(
        rust_toolchain.subprocess, "run", lambda args, **_: calls.append(args[1:])
    )
    rust_toolchain.use_minimal_toolchain()
    assert calls == [
        ["set", "profile", "minimal"],
        ["default", "stable"],
        ["component", "remove", "rust-docs"],
    ]


def test_cargo_lives_in_the_pixi_env_and_comes_first_on_path(tmp_path, monkeypatch):
    monkeypatch.setattr(rust_toolchain, "is_windows", lambda: False)
    monkeypatch.setenv("PATH", "/usr/bin")
    cargo_bin = rust_toolchain.configure_cargo_homes(tmp_path)
    assert cargo_bin == tmp_path / "cargo" / "bin"
    assert os.environ["CARGO_HOME"] == str(tmp_path / "cargo")
    assert os.environ["RUSTUP_HOME"] == str(tmp_path / "rustup")
    assert os.environ["PATH"] == f"{cargo_bin}:/usr/bin"
    rust_toolchain.configure_cargo_homes(tmp_path)
    assert os.environ["PATH"] == f"{cargo_bin}:/usr/bin"


def test_the_setup_fails_when_cargo_does_not_run_afterwards(monkeypatch):
    monkeypatch.setattr(rust_toolchain, "setup_host_toolchain", lambda: None)
    monkeypatch.setattr(rust_toolchain.shutil, "which", lambda _name: None)
    assert rust_toolchain.main() == 1


def test_a_rustup_outside_the_env_does_not_skip_the_env_install(monkeypatch, tmp_path):
    cargo_home = tmp_path / "cargo"
    cargo_home.mkdir()
    cargo_bin = cargo_home / "bin"
    monkeypatch.setenv("CARGO_HOME", str(cargo_home))
    monkeypatch.setattr(rust_toolchain, "is_windows", lambda: False)
    monkeypatch.setattr(rust_toolchain.shutil, "which", lambda _: "/home/u/.cargo/bin/rustup")
    monkeypatch.setattr(rust_toolchain, "download", lambda _url, dest: dest.write_bytes(b""))
    installers = []

    def run(args, **_):
        installers.append(args[0])
        cargo_bin.mkdir()
        (cargo_bin / "rustup").touch()

    monkeypatch.setattr(rust_toolchain.subprocess, "run", run)
    rust_toolchain.install_rustup(cargo_bin)
    assert installers == [str(cargo_home / "rustup-init")]
