import tomllib
from pathlib import Path

MODULES = Path(__file__).resolve().parents[2] / "modules"


def units(folder):
    return tomllib.loads((MODULES / folder / "module.toml").read_text(encoding="utf-8"))["units"]


def test_starting_the_mock_starts_the_node_that_drives_the_robocar():
    assert "?%1.mock@%i" in units("lucy")["mock@"]["wants"]
    command = units("robots/robocar_urdf")["mock@"]["exec"]
    assert command[2:4] == ["robocar_urdf", "robocar_mock.py"]
    params = command[command.index("--params-file") + 1].replace("%w", str(MODULES.parent))
    assert Path(params).is_file()
