import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from macos import warm_up  # noqa: E402


def make_installed(root, *packages):
    for package in packages:
        (root / "install" / package).mkdir(parents=True)


def test_installed_robot_prefers_so101_then_falls_back_to_what_is_installed(tmp_path):
    assert warm_up.installed_robot(tmp_path) is None
    make_installed(tmp_path, "inmoov_urdf")
    assert warm_up.installed_robot(tmp_path) == "inmoov_urdf"
    make_installed(tmp_path, "so_arm101_urdf")
    assert warm_up.installed_robot(tmp_path) == "so_arm101_urdf"


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def nap(self, seconds):
        self.now += seconds


class FakeLucy:
    def __init__(self, *start_codes):
        self.start_codes = list(start_codes)
        self.runs = False
        self.calls = []

    def start(self, with_panel):
        assert not with_panel
        self.runs = True
        return 4004

    def lucyctl(self, *command, **_options):
        self.calls.append(command)
        code = self.start_codes.pop(0) if len(self.start_codes) > 1 else self.start_codes[0]
        return SimpleNamespace(returncode=code)

    def main(self, command):
        self.calls.append((command,))
        self.runs = False


@pytest.fixture
def lucy(tmp_path, monkeypatch):
    fake = FakeLucy(0)
    monkeypatch.setattr(warm_up.lucy_start, "start", fake.start)
    monkeypatch.setattr(warm_up.lucy_start, "PANEL_PORT", tmp_path / "panel.port")
    monkeypatch.setattr(warm_up.running_lucy, "answers", lambda: fake.runs)
    monkeypatch.setattr(warm_up.running_lucy, "lucyctl", fake.lucyctl)
    monkeypatch.setattr(warm_up.running_lucy, "main", fake.main)
    monkeypatch.setattr(warm_up, "RETRY_S", 0)
    for name in warm_up.settings_of_its_own(""):
        monkeypatch.setenv(name, "the user's")
    return fake


def test_the_emulated_robot_starts_without_the_addons_then_lucy_stops(tmp_path, lucy, capsys):
    make_installed(tmp_path, "inmoov_urdf", warm_up.EMULATOR_PACKAGE)
    assert warm_up.main(tmp_path) == 0
    assert lucy.calls == [
        ("start", "emulator.robot@inmoov_urdf", "--arg", "inmoov_urdf", "--wait"),
        ("start", "core.api@inmoov_urdf", "--wait"), ("start", "core.config@inmoov_urdf", "--wait"), ("stop",),
    ]
    assert "Warm-up done" in capsys.readouterr().out


def test_the_warm_up_leaves_the_settings_of_the_user_alone(tmp_path, lucy):
    make_installed(tmp_path, "so_arm101_urdf", warm_up.EMULATOR_PACKAGE)
    warm_up.main(tmp_path)
    assert "the user's" not in [install.os.environ[name] for name in warm_up.settings_of_its_own("")]


def test_a_robot_that_fails_on_a_slow_first_load_is_started_again(tmp_path, lucy, capsys):
    lucy.start_codes = [1, 0]
    make_installed(tmp_path, "so_arm101_urdf", warm_up.EMULATOR_PACKAGE)
    warm_up.main(tmp_path)
    robot = "emulator.robot@so_arm101_urdf"
    assert [call[1:2] for call in lucy.calls][:3] == [(robot,), (robot,), ("core.api@so_arm101_urdf",)]
    assert "Warm-up done" in capsys.readouterr().out


def test_a_config_that_never_loads_is_not_a_warm_up(lucy, monkeypatch):
    lucy.runs = True
    monkeypatch.setattr(warm_up.running_lucy, "lucyctl",
                        lambda *command, **_options: SimpleNamespace(returncode=int("core.config@" in command[1])))
    clock = FakeClock()
    monkeypatch.setattr(warm_up, "RETRY_S", 2)
    assert not warm_up.start_robot("so_arm101_urdf", 5, clock, clock.nap)


def test_a_robot_that_never_starts_ends_at_the_timeout(lucy, monkeypatch):
    clock = FakeClock()
    lucy.start_codes, lucy.runs = [1], True
    monkeypatch.setattr(warm_up, "RETRY_S", 2)
    assert not warm_up.start_robot("so_arm101_urdf", 5, clock, clock.nap)
    assert clock.now == 6


def test_a_running_lucy_is_never_stopped(tmp_path, lucy, capsys):
    lucy.runs = True
    make_installed(tmp_path, "so_arm101_urdf", warm_up.EMULATOR_PACKAGE)
    assert warm_up.main(tmp_path) == 0
    assert lucy.calls == [] and lucy.runs
    assert "Lucy is running" in capsys.readouterr().out


def test_main_skips_without_a_robot_package(tmp_path, lucy):
    assert warm_up.main(tmp_path) == 0
    assert lucy.calls == []


def test_main_skips_without_the_emulator_module(tmp_path, lucy, capsys):
    make_installed(tmp_path, "so_arm101_urdf")
    assert warm_up.main(tmp_path) == 0
    assert lucy.calls == []
    assert "emulator module is not installed" in capsys.readouterr().out


@pytest.fixture
def commands(monkeypatch):
    recorded = []
    monkeypatch.delenv("LUCY_SKIP_WARM_UP", raising=False)
    return recorded, lambda command, check=True, cwd=None: recorded.append((command, check)) or 0


def test_macos_install_warms_up_without_failing_the_install(monkeypatch, commands):
    recorded, run = commands
    monkeypatch.setattr(install.sys, "platform", "darwin")
    install.warm_up_macos_first_launch("/ws", run, lambda _m: None)
    assert recorded == [(["pixi", "run", "-e", "full", "python", "installer/macos/warm_up.py"], False)]


def test_warm_up_is_skipped_off_macos_and_when_opted_out(monkeypatch, commands):
    recorded, run = commands
    monkeypatch.setattr(install.sys, "platform", "linux")
    install.warm_up_macos_first_launch("/ws", run, lambda _m: None)
    monkeypatch.setattr(install.sys, "platform", "darwin")
    monkeypatch.setenv("LUCY_SKIP_WARM_UP", "1")
    install.warm_up_macos_first_launch("/ws", run, lambda _m: None)
    assert recorded == []


def test_build_warms_up_after_the_panel_build(monkeypatch, tmp_path):
    order = []
    monkeypatch.setenv("COLCON_DEFAULTS_FILE", "")
    monkeypatch.setattr(install, "ensure_macos_linker", lambda *a, **k: None)
    monkeypatch.setattr(install, "setup_firmware_toolchain", lambda *a, **k: None)
    monkeypatch.setattr(install, "build_local_realsense_optional", lambda *a, **k: None)
    monkeypatch.setattr(install, "pixi_run", lambda _root, args, _run, _env="full": order.append(args[-1]) or 0)
    monkeypatch.setattr(install, "warm_up_macos_first_launch", lambda *a, **k: order.append("warm-up"))
    install.build_workspace(tmp_path, lambda *a, **k: 0, lambda _m: None)
    assert order[-2:] == ["panel-build", "warm-up"]
