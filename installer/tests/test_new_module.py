import shutil
import sys
import tomllib
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import lucy_cli  # noqa: E402
import module_manifest  # noqa: E402
import new_module  # noqa: E402


@pytest.mark.parametrize("kind", new_module.FOLDERS)
def test_the_example_takes_the_name_of_the_module(kind, tmp_path):
    folder = new_module.create(kind, "red_fox", tmp_path, set())
    assert folder == tmp_path / new_module.FOLDERS[kind] / "red_fox"
    module_manifest.read_manifest(folder / "module.toml")
    texts = [path.read_text(encoding="utf-8") for path in folder.rglob("*") if path.is_file()]
    assert not [text for text in texts if f"example_{kind}" in text.lower() or f"example{kind}" in text.lower()]
    assert any("red_fox" in text or "Red Fox" in text for text in texts)


def test_the_example_robot_has_a_motor_for_each_joint_that_moves(tmp_path):
    robot = new_module.create("robot", "my_arm", tmp_path, set())
    definition = yaml.safe_load((robot / "config" / "robot_definition.yaml").read_text(encoding="utf-8"))
    hinges = ElementTree.parse(robot / "description" / "urdf" / "robot.urdf.xacro").iter(
        "{http://wiki.ros.org/xacro}hinge")
    assert [hinge.get("joint") for hinge in hinges] == [motor["urdf_joint"] for motor in definition["actuators"]]


def test_the_example_program_starts_with_the_robot(tmp_path, monkeypatch):
    examples = shutil.copytree(new_module.EXAMPLES, tmp_path / "examples")
    (examples / "program" / "__pycache__").mkdir(exist_ok=True)
    (examples / "program" / "__pycache__" / "program.pyc").write_bytes(b"\xa1")
    monkeypatch.setattr(new_module, "EXAMPLES", examples)
    folder = new_module.create("program", "my_wave", tmp_path, set())
    unit = tomllib.loads((folder / "module.toml").read_text(encoding="utf-8"))["units"]["program@"]
    assert unit["wanted_by"] == ["core.addons@%i"]
    assert (folder / unit["exec"][-1].removeprefix("%m/")).is_file()
    assert sorted(path.name for path in folder.iterdir()) == ["module.toml", "program.py"]


@pytest.mark.parametrize("name", ["My-Arm", "../arm", "1arm", ""])
def test_a_name_lucy_cannot_use_is_refused(name, tmp_path):
    with pytest.raises(ValueError, match="lowercase letters"):
        new_module.create("robot", name, tmp_path, set())
    assert not list(tmp_path.iterdir())


def test_nothing_is_written_over(tmp_path):
    new_module.create("robot", "my_arm", tmp_path, set())
    with pytest.raises(ValueError, match="already exists"):
        new_module.create("robot", "my_arm", tmp_path, set())
    with pytest.raises(ValueError, match="already has a module named random"):
        new_module.create("addon", "random", tmp_path, {"random"})


def test_a_clone_registers_the_module_and_says_how_to_install_it(tmp_path, monkeypatch, capsys):
    (tmp_path / "installer").mkdir()
    (tmp_path / "installer" / "modules.json").write_text((ROOT / "modules.json").read_text(encoding="utf-8"))
    ran = []
    monkeypatch.setattr(lucy_cli, "ROOT", tmp_path)
    monkeypatch.setattr(lucy_cli, "run", lambda command: ran.append(command) or 0)
    assert lucy_cli.main(["new", "addon", "my_button"]) == 0
    assert (tmp_path / "modules" / "addons" / "my_button" / "panel" / "index.tsx").is_file()
    assert ran[0][-1] == "installer/gen_modules.py" and "lucy add my_button" in capsys.readouterr().out
    assert lucy_cli.main(["new", "addon", "random"]) == 2
