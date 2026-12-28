"""The prebuilt Lucy needs what a clone needs: these files repeat it, so they must not drift."""

import hashlib
import os
import re
import shlex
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
import lucy_cli  # noqa: E402
import module_packages  # noqa: E402
import module_selection  # noqa: E402
import write_workspace  # noqa: E402

URL = "https://example.org/v1"
BUILD_ONLY = {"lld", "libclang", "libclang13", "pkg-config"}


@pytest.fixture
def packages(tmp_path):
    built = [tmp_path / "osx-arm64" / "lucy-1-h1_0.conda", tmp_path / "win-64" / "lucy-1-h2_0.conda"]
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


def test_each_platform_downloads_its_own_package_and_checks_it(packages):
    manifest = tomllib.loads(write_workspace.render(packages, URL))
    for package in packages:
        assert manifest["target"][package.parent.name]["dependencies"]["lucy"] == {
            "url": f"{URL}/{package.name}", "sha256": hashlib.sha256(package.name.encode()).hexdigest()}


def test_lucy_add_offers_every_addon_and_robot():
    catalog = module_selection.catalog()
    offered = {m["id"] for m in module_packages.packaged(catalog)}
    optional = {m["id"] for m in catalog["modules"] if m["module_type"] in ("addon", "robot")} - set(module_packages.in_lucy(catalog))
    assert offered == optional
    assert module_packages.with_required("inmoov_urdf", catalog) == ["inmoov_urdf"]  # In simulation: no board firmware.
    assert module_packages.with_required("robocar_urdf", catalog) == ["teleop_gamepad", "video_stream", "robocar_urdf"]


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
    assert manifest["environments"]["modules"]["features"] == ["teleop_gamepad", "video_stream", "robocar_urdf"]
    assert "features" not in manifest["environments"]["default"]
    robocar = manifest["feature"]["robocar_urdf"]["target"]
    assert set(robocar) == {"osx-arm64", "win-64"} and set(robocar["win-64"]["dependencies"]) == set(names)
    assert robocar["win-64"]["dependencies"]["lucy-robocar-urdf"]["url"] == f"{URL}/lucy-robocar-urdf-1-h_0.conda"


def test_an_installed_lucy_uses_the_platforms_and_channels_of_a_clone(packages):
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["workspace"]
    installed = tomllib.loads(write_workspace.render(packages, URL))["workspace"]
    assert all(platform in clone["platforms"] for platform in installed["platforms"])
    assert (installed["channels"], installed["requires-pixi"]) == (clone["channels"], clone["requires-pixi"])


def test_an_installed_lucy_uses_the_dds_settings_of_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    windows = (PREBUILT / "activate.bat").read_text(encoding="utf-8")
    for name in ("RMW_IMPLEMENTATION", "CYCLONEDDS_URI"):
        assert f'@set "{name}={clone["target"]["win"]["activation"]["env"][name]}"' in windows
    macos = clone["feature"]["core"]["target"]["osx-arm64"]["activation"]["env"]
    unix = (PREBUILT / "activate.sh").read_text(encoding="utf-8")
    assert f'export RMW_IMPLEMENTATION={macos["RMW_IMPLEMENTATION"]}\n' in unix


def test_the_archive_holds_all_an_installed_lucy_needs(tmp_path):
    for name in ("pixi.toml", "pixi.lock", *write_workspace.LAUNCHERS):
        (tmp_path / name).write_text(name)
    write_workspace.pack(tmp_path)
    with tarfile.open(tmp_path / write_workspace.ARCHIVE) as archive:
        assert archive.getnames() == ["pixi.toml", "pixi.lock", "lucy", "lucy.cmd"]


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX launcher")
@pytest.mark.parametrize("args, expected", [([], "run --locked lucy"), (["allow-usb", "x"], "run --locked lucy allow-usb x")])
def test_the_launcher_runs_the_lucy_command(tmp_path, args, expected):
    fake = tmp_path / "pixi"
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    run = subprocess.run([str(PREBUILT / "lucy"), *args], capture_output=True, text=True,
                         env={**os.environ, "PIXI_HOME": str(tmp_path), "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}, check=True)
    assert run.stdout.strip() == expected


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX launcher")
def test_the_launcher_replaces_its_lucy_outside_the_environment_that_goes_away(tmp_path):
    shutil.copy2(PREBUILT / "lucy", tmp_path)
    script = tmp_path / ".pixi" / "envs" / "default" / "share" / "lucy" / "installer" / "install.sh"
    script.parent.mkdir(parents=True)
    script.write_text('echo "$LUCY_DIR $* ${PIXI_PROJECT_ROOT:-no environment}"\n')
    env = {name: value for name, value in os.environ.items() if not name.startswith("PIXI")}
    run = subprocess.run([str(tmp_path / "lucy"), "install", "--dev", "--plain"], cwd="/", env=env, capture_output=True, text=True, check=True)
    assert run.stdout.strip() == f"{tmp_path.resolve()} --dev --plain no environment"


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows launcher")
@pytest.mark.parametrize("args, expected", [([], "run --locked lucy"), (["list", "x"], "run --locked lucy list x")])
def test_the_windows_launcher_runs_the_lucy_command(tmp_path, args, expected):
    (tmp_path / "pixi.cmd").write_text("@echo %*\n")
    run = subprocess.run(["cmd", "/c", str(PREBUILT / "lucy.cmd"), *args], capture_output=True, text=True, check=True,
                         env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"})
    assert run.stdout.strip() == expected


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows launcher")
def test_the_windows_launcher_says_where_the_user_is(tmp_path):
    (tmp_path / "pixi.cmd").write_text("@echo %LUCY_CALLER_DIR%\n")
    run = subprocess.run(["cmd", "/c", str(PREBUILT / "lucy.cmd")], cwd=tmp_path, capture_output=True, text=True, check=True,
                         env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"})
    assert os.path.samefile(run.stdout.strip(), tmp_path)


def test_the_package_holds_the_files_its_units_run(tmp_path):
    catalog = module_selection.catalog()
    modules = module_selection.resolve(module_selection.profile("default", catalog), catalog)
    build_workspace.install_unit_files(tmp_path, modules, catalog)
    for module in (m for m in catalog["modules"] if m["id"] in modules):
        manifest = (tmp_path / module["path"] / "module.toml").read_text(encoding="utf-8")
        for unit in tomllib.loads(manifest).get("units", {}).values():
            for word in unit.get("exec", []):
                if word.startswith("%w/modules") and "%1" not in word:
                    assert (tmp_path / word.removeprefix("%w/")).is_file(), word
    assert (tmp_path / "modules/robots/so_arm101_urdf/config/control.launch.yaml").is_file()
    assert (tmp_path / "modules/backends/hardware/udev/99-lucy-usb-serial.rules").is_file()
    assert not (tmp_path / "modules/backends/hardware/firmwares/host/Cargo.toml").exists()
    usb_access = tmp_path / "modules/backends/hardware/scripts/firmware_usb_access.py"
    show = f"import runpy; print(runpy.run_path({str(usb_access)!r})['ALLOW_USB'])"
    assert subprocess.run([sys.executable, "-c", show], check=True, capture_output=True, text=True).stdout == "lucy allow-usb\n"


def test_the_package_holds_what_its_commands_run(tmp_path):
    build_workspace.install_commands(tmp_path)
    build_workspace.install_unit_files(tmp_path, ["control_panel", "hardware"], module_selection.catalog())
    task = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))["tasks"]["lucy"]["cmd"]
    imports = "import runpy, sys; sys.path.insert(0, sys.argv[1].rpartition('/')[0]); runpy.run_path(sys.argv[1])"
    for script in {shlex.split(task)[1].removeprefix("$LUCY_ROOT/"), "installer/lucy_start.py", "installer/prebuilt/panel_build.py", "installer/prebuilt/pick_modules.py",
                   "installer/module_commands.py", *(command[0] for command in lucy_cli.SCRIPTS.values())}:
        subprocess.run([sys.executable, "-c", imports, (tmp_path / script).as_posix()], check=True,
                       env={**os.environ, "PIXI_PROJECT_ROOT": str(tmp_path)})


def test_lucy_runs_from_a_folder_with_a_space(tmp_path):
    command = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))["tasks"]["lucy"]["cmd"]
    folder = tmp_path / "My Robots"
    script = folder / re.search(r"\$LUCY_ROOT/([\w/]+\.py)", command)[1]
    script.parent.mkdir(parents=True)
    script.write_text("import sys; print('ran', sys.argv[1:])")
    (folder / "pixi.toml").write_text(
        '[workspace]\nname = "lucy"\nchannels = []\nplatforms = ["linux-64", "linux-aarch64", "osx-64", "osx-arm64", "win-64"]\n'
        f"[tasks]\nlucy = {{ cmd = '{command}' }}\n")
    ran = subprocess.run(["pixi", "run", "--manifest-path", str(folder / "pixi.toml"), "lucy", "new", "robot"],
                         env={**os.environ, "LUCY_ROOT": str(folder)}, capture_output=True, text=True)
    assert "ran ['new', 'robot']" in ran.stdout, ran.stderr


def test_the_package_holds_the_sources_of_its_panel(tmp_path):
    import build_workspace

    catalog = module_selection.catalog()
    build_workspace.install_panel_sources(tmp_path, ["poses", "cli"], catalog)
    assert (tmp_path / "control_panel" / "src" / "main.tsx").is_file()
    assert (tmp_path / "modules" / "addons" / "poses" / "panel" / "index.tsx").is_file()
    # What the panel imports from outside src/ goes with it.
    for source in (tmp_path / "control_panel" / "src").rglob("*.tsx"):
        for path in re.findall(r"from '([./]+/docs/[^'?]+)", source.read_text(encoding="utf-8")):
            assert (source.parent / path).is_file(), f"{source}: {path}"


def test_an_installed_lucy_builds_its_panel_with_the_tools_of_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["dependencies"]
    installed = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))
    tools = installed["feature"]["panel"]["dependencies"]
    assert tools and tools == {name: clone[name] for name in tools}
    assert installed["environments"]["panel"] == {"features": ["panel"], "no-default-feature": True}


def test_the_packaged_panel_keeps_the_units_of_a_clone():
    clone, packaged = (tomllib.loads(path.read_text(encoding="utf-8")) for path in (
        ROOT / "control_panel" / "module.toml", PREBUILT / "control_panel.toml"))
    clone["units"]["dev"] |= {key: packaged["units"]["dev"][key] for key in ("description", "exec")}
    clone["units"]["dev"].pop("restart_on", None)  # Vite reads the addons when it starts, a built panel does not.
    assert packaged == clone
