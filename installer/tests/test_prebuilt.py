"""The prebuilt Lucy needs what a clone needs: these files repeat it, so they must not drift."""

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())
PREBUILT = ROOT / "installer" / "prebuilt"
sys.path[:0] = [str(ROOT / "installer"), str(PREBUILT)]
import build_workspace  # noqa: E402
import module_packages  # noqa: E402
import module_selection  # noqa: E402
import write_workspace  # noqa: E402

URL = "https://example.org/v1"
BUILD_ONLY = {"lld", "libclang", "libclang13", "pkg-config"}


@pytest.fixture
def packages(tmp_path):
    built = [tmp_path / platform / f"lucy-1-{build}.conda" for platform, build in (("linux-64", "h0_0"), ("osx-arm64", "h1_0"), ("win-64", "h2_0"))]
    for package in built:
        package.parent.mkdir()
        package.write_bytes(package.name.encode())
    return built


def is_build_only(package):
    return package in BUILD_ONLY or package.startswith("colcon-")


def package_module_features():
    catalog = module_selection.catalog()
    installed = module_selection.resolve(module_selection.profile("default", catalog), catalog)
    return [m["id"] for m in catalog["modules"] if m["pixi_feature"] and m["id"] in installed]


def feature_dependencies(selector=None):
    features = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["feature"]
    tables = [features[name] for name in package_module_features()]
    if selector:
        tables = [table.get("target", {}).get(selector, {}) for table in tables]
    return {name for table in tables for name in table.get("dependencies", {}) if not is_build_only(name)}


def recipe_run_dependencies(condition=None):
    recipe = yaml.safe_load((PREBUILT / "recipe.yaml").read_text(encoding="utf-8"))
    run = recipe["requirements"]["run"]
    if condition:
        return {entry["then"].split()[0] for entry in run if isinstance(entry, dict) and entry["if"] == condition}
    return {entry.split()[0] for entry in run if isinstance(entry, str)}


def test_the_package_depends_on_what_its_modules_need():
    # The packages built against the mutex depend on it, so the recipe only names it to build.
    assert recipe_run_dependencies() == feature_dependencies() - {"ros2-distro-mutex"} | {"python"}
    assert recipe_run_dependencies("osx") == feature_dependencies("osx-arm64")
    assert recipe_run_dependencies("win") == feature_dependencies("win-64")


def run_recipe_ros_checks(tmp_path, broken=None):
    """Run the recipe's own checks of the ROS packages on the sources, with one package that cannot be imported."""
    core = ROOT / "modules" / "core"
    share = tmp_path / "prefix" / "share"
    index = share / "ament_index" / "resource_index" / "packages"
    index.mkdir(parents=True)
    (index / "lucy_config_pipeline").touch()
    shutil.copytree(core / "config_pipeline" / "launch", share / "lucy_config_pipeline" / "launch")
    # Colcon generates lucy_msgs: any message name exists in this one.
    messages = tmp_path / "messages" / "lucy_msgs"
    messages.mkdir(parents=True)
    (messages / "__init__.py").touch()
    for kind in ("action", "msg", "srv"):
        (messages / f"{kind}.py").write_text("def __getattr__(name):\n    return type(name, (), {})\n", encoding="utf-8")
    if broken:
        package = tmp_path / "broken" / broken
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("raise ImportError('broken package')\n", encoding="utf-8")
    sources = [tmp_path / "broken", messages.parent, *(core / name for name in ("config_pipeline", "config_store", "config_generator"))]
    env = {**os.environ, "ROS_LOG_DIR": str(tmp_path / "log")}
    for name, paths in (("PYTHONPATH", sources), ("AMENT_PREFIX_PATH", [tmp_path / "prefix"])):
        env[name] = os.pathsep.join([*map(str, paths), *filter(None, [env.get(name)])])
    recipe = yaml.safe_load((PREBUILT / "recipe.yaml").read_text(encoding="utf-8"))
    commands = [c for test in recipe["tests"] for c in test.get("script", []) if not c.startswith("lucyd ")]
    return [subprocess.run(c, shell=True, cwd=tmp_path, env=env, capture_output=True, text=True) for c in commands]


def test_the_recipe_accepts_a_working_config_pipeline(tmp_path):
    results = run_recipe_ros_checks(tmp_path)
    assert results and all(r.returncode == 0 for r in results), results


@pytest.mark.parametrize("package", ["lucy_config_generator", "lucy_config_store", "lucy_msgs"])
def test_the_recipe_refuses_a_package_the_config_pipeline_cannot_import(tmp_path, package):
    results = run_recipe_ros_checks(tmp_path, broken=package)
    assert any(r.returncode != 0 and "broken package" in r.stderr for r in results), results


def test_each_platform_downloads_its_own_package_and_checks_it(packages):
    manifest = tomllib.loads(write_workspace.render(packages, URL))
    for package in packages:
        assert manifest["target"][package.parent.name]["dependencies"]["lucy"] == {
            "url": f"{URL}/{package.name}", "sha256": hashlib.sha256(package.name.encode()).hexdigest()}


def test_nothing_in_the_manifest_makes_pixi_warn(packages):
    mac = [package for package in packages if package.parent.name.startswith("osx-")]
    assert "libgl-devel" not in write_workspace.render(mac, URL)
    assert "[feature.gazebo.target.linux.dependencies]" in write_workspace.render(packages, URL)
    # RoboStack names conda-forge its base, which goes first (CEP 42).
    for manifest in (ROOT / "pixi.toml", PREBUILT / "workspace.toml"):
        channels = tomllib.loads(manifest.read_text(encoding="utf-8"))["workspace"]["channels"]
        assert [channel.rsplit("/", 1)[1] for channel in channels] == ["conda-forge", "robostack-jazzy"]


def test_every_addon_robot_and_backend_with_ros_code_has_a_package():
    catalog = module_selection.catalog()
    offered = {m["id"] for m in module_packages.packaged(catalog)}
    optional = {m["id"] for m in catalog["modules"] if m["module_type"] in ("addon", "robot", "backend") and m["packages"]} - set(module_packages.in_lucy(catalog))
    assert offered == optional - {"gazebo"}
    assert module_packages.with_required("inmoov_urdf", catalog) == ["inmoov_urdf"]  # In simulation: no board firmware.
    assert module_packages.with_required("robocar_urdf", catalog) == ["teleop_gamepad", "video_stream", "robocar_urdf"]


def test_the_packaged_panel_holds_the_interface_of_every_module(tmp_path, monkeypatch):
    clone, prefix = tmp_path / "clone", tmp_path / "prefix"
    (clone / "installer").mkdir(parents=True)
    shutil.copy(ROOT / module_selection.CATALOG, clone / module_selection.CATALOG)
    (clone / "control_panel" / "dist").mkdir(parents=True)
    built = []

    def run(command, **options):
        if command[1:] == ["build"]:
            built.extend(options["env"]["LUCY_PANEL_MODULES"].split(","))

    monkeypatch.setattr(build_workspace, "ROOT", clone)
    monkeypatch.setattr(build_workspace, "ros_prefix", lambda: prefix)
    monkeypatch.setattr(build_workspace.subprocess, "run", run)
    monkeypatch.setenv("CPU_COUNT", "1")
    build_workspace.main()
    with_panel = {m["id"] for m in module_selection.catalog()["modules"] if m["panel"]}
    assert with_panel and with_panel <= set(built), with_panel - set(built)


def test_a_module_package_depends_on_what_the_module_needs():
    catalog = module_selection.catalog()
    outputs = {o["package"]["name"]: o for o in module_packages.recipe(catalog)["outputs"][1:]}
    assert outputs["lucy-robocar-urdf"]["requirements"]["run"] == [
        "lucy ==${{ version }}", "lucy-teleop-gamepad ==${{ version }}", "lucy-video-stream ==${{ version }}"]
    assert "ros-jazzy-joy *" in outputs["lucy-teleop-gamepad"]["requirements"]["run"]
    names = [name for m in module_packages.packaged(catalog) for name in m["packages"]]
    assert len(names) == len(set(names)) and not {glob for o in outputs.values() for glob in o["build"]["files"]} & {"**"}


def test_adding_a_module_only_names_its_feature(tmp_path, packages):
    names = ("lucy-robocar-urdf", "lucy-teleop-gamepad", "lucy-video-stream")
    modules = [tmp_path / platform / f"{name}-1-h_0.conda" for platform in ("osx-arm64", "win-64") for name in names]
    for module in modules:
        module.write_bytes(module.name.encode())
    manifest = tomllib.loads(write_workspace.render(packages, URL, modules))
    assert manifest["environments"]["modules"]["features"] == ["teleop_gamepad", "video_stream", "robocar_urdf", "gazebo", "ros_gui", "build"]
    assert "features" not in manifest["environments"]["default"]
    robocar = manifest["feature"]["robocar_urdf"]["target"]
    assert set(robocar) == {"osx-arm64", "win-64"} and set(robocar["win-64"]["dependencies"]) == set(names)
    assert robocar["win-64"]["dependencies"]["lucy-robocar-urdf"]["url"] == f"{URL}/lucy-robocar-urdf-1-h_0.conda"


def test_an_installed_lucy_uses_the_platforms_and_channels_of_a_clone(packages):
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["workspace"]
    installed = tomllib.loads(write_workspace.render(packages, URL))["workspace"]
    assert all(platform in clone["platforms"] for platform in installed["platforms"])
    assert (installed["channels"], installed["requires-pixi"]) == (clone["channels"], clone["requires-pixi"])


def test_a_module_without_a_package_brings_the_libraries_it_is_compiled_with(packages):
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["feature"]
    installed = tomllib.loads(write_workspace.render(packages, URL))["feature"]
    assert installed["gazebo"] == clone["gazebo"]
    assert installed["ros_gui"]["dependencies"] == clone["ros_gui"]["dependencies"]


def test_an_installed_lucy_compiles_and_talks_as_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    installed = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))
    tools = installed["feature"]["build"]["dependencies"]
    assert {name: version for name, version in clone["dependencies"].items() if name in tools}.items() <= tools.items()
    env = clone["feature"]["core"]["target"]["osx-arm64"]["activation"]["env"]
    for table in (installed["target"]["osx"], installed["feature"]["build"]["target"]["osx-arm64"]):
        for name, value in table["activation"]["env"].items():
            assert value.replace("$PIXI_PROJECT_ROOT/../..", "$PIXI_PROJECT_ROOT") == env[name]


def test_the_packages_are_locked_from_this_computer_then_named_at_their_published_address(tmp_path, packages, monkeypatch):
    run = subprocess.run

    def run_without_pixi(command, **options):
        if command[0] != "pixi":
            return run(command, **options)
        manifest = (tmp_path / "pixi.toml").read_text(encoding="utf-8")
        assert URL not in manifest and all(package.as_uri() in manifest for package in packages)
        # Pixi writes the address of a local package in its lock as a plain path.
        (tmp_path / "pixi.lock").write_text("".join(f"- conda: {package.as_posix()}\n" for package in packages), encoding="utf-8")

    monkeypatch.setattr(write_workspace, "PACKAGES", tmp_path)
    monkeypatch.setattr(sys, "argv", ["write_workspace.py", URL])
    monkeypatch.setattr(subprocess, "run", run_without_pixi)
    assert write_workspace.main() == 0
    with tarfile.open(tmp_path / write_workspace.ARCHIVE) as archive:
        published = {name: archive.extractfile(name).read().decode() for name in ("pixi.toml", "pixi.lock")}
    assert published["pixi.toml"] == write_workspace.render(packages, URL)
    assert published["pixi.lock"] == "".join(f"- conda: {URL}/{package.name}\n" for package in packages)


def test_the_archive_holds_all_that_installs_the_packages(tmp_path):
    for name in ("pixi.toml", "pixi.lock", "commit"):
        (tmp_path / name).write_text(name)
    write_workspace.pack(tmp_path)
    with tarfile.open(tmp_path / write_workspace.ARCHIVE) as archive:
        assert archive.getnames() == ["pixi.toml", "pixi.lock", "commit"]


def test_an_installed_lucy_builds_its_panel_with_the_tools_of_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["dependencies"]
    installed = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))
    tools = installed["feature"]["panel"]["dependencies"]
    assert tools and tools == {name: clone[name] for name in tools}
    assert installed["environments"]["panel"] == {"features": ["panel"], "no-default-feature": True}
