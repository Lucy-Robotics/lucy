import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from host.egl_driver import has_egl_driver, mesa_egl_install_command  # noqa: E402


def test_a_vendor_json_in_any_glvnd_directory_is_an_egl_driver(tmp_path):
    empty, vendors = tmp_path / "empty", tmp_path / "vendors"
    empty.mkdir()
    vendors.mkdir()
    (vendors / "50_mesa.json").write_text("{}")

    assert has_egl_driver([tmp_path / "missing", empty, vendors])


def test_empty_or_missing_glvnd_directories_mean_no_egl_driver(tmp_path):
    (tmp_path / "empty").mkdir()

    assert not has_egl_driver([tmp_path / "missing", tmp_path / "empty"])


def test_mesa_is_installed_with_the_package_manager_the_host_has():
    assert mesa_egl_install_command(lambda tool: tool == "dnf") == [
        "dnf", "install", "-y", "mesa-libEGL", "mesa-dri-drivers"]
    assert mesa_egl_install_command(lambda tool: tool in ("apt-get", "pacman"))[0] == "apt-get"


def test_no_known_package_manager_gives_no_install_command():
    assert mesa_egl_install_command(lambda _tool: None) is None
