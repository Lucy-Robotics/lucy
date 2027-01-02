import json
import subprocess
import sys

import pytest
from lucy_folder import CATALOG, INSTALLER, Lucy, module

sys.path.insert(0, str(INSTALLER))
from host.disk_space import pixi_platform  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for pixi and colcon")
MB = 1_000_000
PACKAGES = {"lucy": (1, ["python"]), "python": (30, []), "opencv": (20, ["python", "qt"]), "qt": (50, ["python"]),
            "gz": (100, ["qt"]), "rust": (200, [])}
MANIFEST = """
[dependencies]
lucy = "*"

[environments]
modules = {{ features = ["camera", "gazebo", "build"] }}

[feature.camera.dependencies]
opencv = "*"

[feature.gazebo.target.{platform}.dependencies]
gz = "*"

[feature.gazebo.target.other-64.dependencies]
python = "*"

[feature.build.dependencies]
rust = "*"
"""


LAUNCHES = """
[units."simulation@"]
requires = ["gazebo.robot@%i"]

[[units."simulation@".args]]
name = "robot"
module_files = ["world/physics.xml"]

[units."real@"]
requires = ["real.robot@%i"]
"""
ROBOTS = [{**module("arm", "robot"), "when": {"real": ["board"]}}, {**module("car", "robot", requires=("core", "camera")), "when": {}},
          module("real", "backend")]


def lock(environment):
    urls = {name: f"https://prefix.dev/conda-forge/noarch/{name}-1.0-h0_0.conda" for name in PACKAGES}
    listed = "".join(f"      - conda: {url}\n" for url in urls.values())
    described = "".join(f"- conda: {urls[name]}\n  depends:\n" + "".join(f"  - {needed} >=1\n" for needed in depends)
                        + f"  size: {size * MB}\n" for name, (size, depends) in PACKAGES.items())
    return f"environments:\n  {environment}:\n    packages:\n      {pixi_platform()}:\n{listed}packages:\n{described}"


def sizes(tmp_path, installed, has_packages=True, changed=()):
    lucy = Lucy(tmp_path, has_packages)
    (lucy.root / "modules/lucy").mkdir()
    (lucy.root / "modules/lucy/module.toml").write_text(LAUNCHES)
    (lucy.root / "modules/robots/arm/world").mkdir(parents=True)
    (lucy.root / "modules/robots/arm/world/physics.xml").touch()
    catalog = {**CATALOG, "modules": [{**m, "pixi_feature": m["id"] in ("camera", "gazebo")} for m in [*CATALOG["modules"], *ROBOTS]],
               "environments": [{"name": "minimal", "features": []}, {"name": "full", "features": ["camera", "gazebo"]}]}
    (lucy.root / "installer" / "modules.json").write_text(json.dumps(catalog))
    (lucy.root / "installer" / "extraction_ratios.json").write_text(json.dumps({pixi_platform(): {"qt": 2.0}}))
    (lucy.root / ".lucy" / "config.json").write_text(json.dumps({"modules": installed}))
    (lucy.root / ".lucy" / "compiled.json").write_text(json.dumps({"files": dict.fromkeys(changed, 1)}))
    (lucy.root / "modules/addons/camera/camera/mesh.stl").write_bytes(b"0" * 5000)
    home = lucy.packages if has_packages else lucy.root
    (home / "pixi.toml").write_text(MANIFEST.format(platform=pixi_platform()))
    (home / "pixi.lock").write_text(lock("modules" if has_packages else "full"))
    panel = tmp_path / "prefix" / "share" / "lucy" / "panel" if has_packages else lucy.root / "control_panel" / "public"
    panel.mkdir(parents=True)
    subprocess.run([sys.executable, "installer/module_sizes.py"], cwd=lucy.root, env=lucy.env, check=True)
    return json.loads((panel / "module_sizes.json").read_text())


def test_a_module_takes_its_packages_once_extracted_and_its_own_files(tmp_path):
    camera = sizes(tmp_path, [])["camera"]
    own_files = 4096 + 8192
    assert camera == {"download": 70 * MB, "disk": 20 * 5.8 * MB + 50 * 2 * MB + own_files, "tools": 0, "shared": 0, "shared_with": []}


def test_what_compiles_a_module_without_a_package_is_counted_apart(tmp_path):
    gazebo = sizes(tmp_path, [])["gazebo"]
    assert (gazebo["download"], gazebo["tools"]) == ((100 + 50) * MB, 200 * 5.8 * MB)


@pytest.mark.parametrize("installed", [[], ["gazebo"]])
def test_the_tools_that_a_changed_lucy_needs_anyway_are_not_counted(tmp_path, installed):
    assert sizes(tmp_path, installed, changed=["modules/core/x.py"])["gazebo"]["tools"] == 0


def test_what_an_installed_module_already_brought_is_not_counted_again(tmp_path):
    camera = sizes(tmp_path, ["gazebo"])["camera"]
    assert camera["download"] == 20 * MB
    assert (camera["shared"], camera["shared_with"]) == (50 * 2 * MB, ["gazebo"])


def test_an_installed_module_takes_as_much_as_before_it_was_added(tmp_path):
    (tmp_path / "before").mkdir()
    (tmp_path / "after").mkdir()
    before, after = sizes(tmp_path / "before", [])["gazebo"], sizes(tmp_path / "after", ["gazebo"])["gazebo"]
    assert {**before, "robots": {}} == {**after, "robots": {}}


def test_a_module_that_is_only_an_interface_takes_nothing(tmp_path):
    assert sizes(tmp_path, [])["random"] == {"download": 0, "disk": 0, "tools": 0, "shared": 0, "shared_with": []}


def test_a_compiled_lucy_already_has_the_compilers_and_the_files(tmp_path):
    found = sizes(tmp_path, [], has_packages=False)
    assert found["gazebo"]["download"] == 150 * MB
    assert found["camera"]["disk"] == 20 * 5.8 * MB + 50 * 2 * MB


def test_a_robot_without_the_files_of_a_backend_does_not_run_on_it(tmp_path):
    found = sizes(tmp_path, [])
    assert (found["gazebo"]["robots"]["car"], found["gazebo"]["robots"]["arm"]["missing"]) == (None, ["arm", "gazebo"])
    assert found["real"]["robots"]["car"]["missing"] == ["car", "real"]


def test_a_robot_only_misses_what_another_one_did_not_bring(tmp_path):
    robots = sizes(tmp_path, ["car", "gazebo", "real"])["gazebo"]["robots"]
    assert (robots["arm"]["missing"], robots["arm"]["download"]) == (["arm"], 0)


def test_a_robot_that_needs_a_board_misses_its_firmware_on_the_real_backend_only(tmp_path):
    found = sizes(tmp_path, ["arm", "gazebo", "real"])
    assert (found["real"]["robots"]["arm"]["missing"], found["real"]["robots"]["arm"]["tools"]) == (["board"], 0)
    assert found["gazebo"]["robots"]["arm"]["missing"] == []


def test_an_installed_pair_misses_nothing(tmp_path):
    installed = sizes(tmp_path, ["arm", "real", "board"])["real"]["robots"]["arm"]
    assert installed == {"missing": [], "download": 0, "disk": 0, "tools": 0, "shared": 0, "shared_with": []}
