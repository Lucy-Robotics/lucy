import tomllib
from pathlib import Path

MODULES = Path(__file__).resolve().parents[2] / "modules"


def units(folder):
    return tomllib.loads((MODULES / folder / "module.toml").read_text(encoding="utf-8"))["units"]


def test_starting_the_emulator_starts_the_node_that_drives_the_robocar():
    assert "?%1.emulator@%i" in units("lucy")["emulator@"]["wants"]
    command = units("robots/robocar_urdf")["emulator@"]["exec"]
    assert command[2:4] == ["robocar_urdf", "robocar_emulator.py"]
    params = command[command.index("--params-file") + 1].replace("%w", str(MODULES.parent))
    assert Path(params).is_file()
