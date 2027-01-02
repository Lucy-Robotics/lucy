"""A Lucy in a temporary folder, with stand-ins for Pixi and what it runs."""

import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[1]
# `pixi exec` runs git, `pixi run` runs the command, the others only change or read the manifest of the packages.
PIXI = f"""#!{sys.executable}
import json, os, pathlib, re, signal, subprocess, sys, time
words = sys.argv[1:]
if words[0] == "exec":
    os.execvp("git", words[3:])
if words[0] == "run":
    if "yarn" in words:
        sys.exit("no yarn in this test")
    os.execv(sys.executable, words[words.index("python"):])
manifest = pathlib.Path(words[words.index("--manifest-path") + 1])
if words[0] == "workspace":
    picks = json.dumps([words[i + 1] for i, word in enumerate(words) if word == "--feature"])
    text = re.sub("^default = .*", f'default = {{{{ features = {{picks}}, solve-group = "lucy" }}}}', manifest.read_text(), flags=re.M)
    manifest.write_text(text)
elif (manifest.parent / "offline").exists():
    sys.exit(1)
elif (manifest.parent / "stopped").exists():
    packages = subprocess.check_output(["ps", "-o", "ppid=", "-p", str(os.getppid())])  # the parent of pixi_install.py
    os.kill(int(packages), signal.SIGTERM)
    time.sleep(30)
"""
WORKSPACE = """[environments]
default = { solve-group = "lucy" }
modules = { features = ["camera", "gazebo", "build"], solve-group = "lucy" }
"""


def module(name, kind, packages=(), requires=("core",)):
    folder = {"core": "core", "firmware": f"backends/hardware/{name}"}.get(kind, f"{kind}s/{name}")
    return {"id": name, "name": name, "description": "", "module_type": kind, "requires": [r for r in requires if r != name],
            "packages": list(packages), "pixi_feature": False, "path": f"modules/{folder}"}


CATALOG = {"modules": [module("core", "core", ["lucy_msgs", "lucy_tools"]), module("random", "addon"),
                       module("camera", "addon", ["lucy_camera"]), module("gazebo", "backend", ["lucy_gazebo"]),
                       module("board", "firmware", ["lucy_board"])],
           "environments": [{"name": "minimal", "features": []}, {"name": "full", "features": []}],
           "profiles": {"default": ["random"]}}
MAKER = {f"GIT_{who}_{what}": "maker@example.com" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}


def git(folder, *command):
    return subprocess.run(["git", *command], cwd=folder, env={**os.environ, **MAKER}, check=True, capture_output=True,
                          text=True).stdout.strip()


class Lucy:
    def __init__(self, folder, has_packages):
        self.root, self.has_packages = folder / "lucy", has_packages
        self.modules, self.builds, self.packages = self.root / "modules", folder / "builds", self.root / ".lucy" / "packages"
        skipped = shutil.ignore_patterns("tests", "__pycache__")
        for name in ("installer", "launcher"):
            shutil.copytree(INSTALLER.parent / name, self.root / name, ignore=skipped)
        for entry in CATALOG["modules"]:
            home = self.root / entry["path"]
            home.mkdir(parents=True)
            (home / "module.toml").touch()
            for package in entry["packages"]:
                (home / package.removeprefix("lucy_")).mkdir()
                (home / package.removeprefix("lucy_") / "package.xml").write_text(f"<package><name>{package}</name></package>")
        python = Path("modules", "core", "config_generator", "lucy_config_generator")
        shutil.copytree(INSTALLER.parent / python, self.root / python, ignore=skipped)
        (self.root / "installer" / "modules.json").write_text(json.dumps(CATALOG))
        (self.root / "pixi.toml").touch()
        (self.root / ".gitignore").write_text("/.lucy/\n/install/\n/build/\n__pycache__/\n")
        self.log_as(self.root / "install.py", "sys.argv[1:]")
        git(self.root, "init", "-q", "-b", "master")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "release")
        (self.root / ".lucy").mkdir()
        (self.root / ".lucy" / "installed.json").write_text(json.dumps({"modules": ["core", "random"], "environment": "minimal"}))
        if has_packages:
            self.packages.mkdir()
            (self.packages / "pixi.toml").write_text(WORKSPACE)
            (self.packages / "pixi.lock").touch()
            (self.packages / "commit").write_text(git(self.root, "rev-parse", "HEAD") + "\n")
        self.bin = folder / "bin"
        self.bin.mkdir()
        (self.bin / "pixi").write_text(PIXI)
        # What it compiles lands in install/, as with colcon.
        self.log_as(self.bin / "colcon", "sys.argv[sys.argv.index('--packages-select') + 1:sys.argv.index('--cmake-args')]",
                    "    pathlib.Path('install', word).mkdir(parents=True, exist_ok=True)\n    print('Finished <<<', word)")
        for tool in ("pixi", "colcon"):
            (self.bin / tool).chmod(0o755)
        self.env = {**os.environ, **MAKER, "HOME": str(folder), "LUCY_YES": "1", "CONDA_PREFIX": str(folder / "prefix"),
                    "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}

    def log_as(self, path, words, each="    pass"):
        path.write_text(f"#!{sys.executable}\nimport pathlib, sys\nwords = {words}\nfor word in words:\n{each}\n"
                        f"pathlib.Path({str(self.builds)!r}).open('a').write(' '.join(words) + '\\n')\n")

    def __call__(self, *words, cwd=None):
        return subprocess.run([sys.executable, str(self.root / "installer" / "lucy_cli.py"), *map(str, words)], cwd=cwd,
                              env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def installed(self):
        return json.loads((self.root / ".lucy" / "installed.json").read_text())

    def built(self):
        """What ran since the last call: the arguments of install.py, or the ROS packages colcon got."""
        lines = self.builds.read_text().splitlines() if self.builds.exists() else []
        self.builds.unlink(missing_ok=True)
        return lines

    def git(self, *command, cwd):
        return git(cwd, *command)

    def publish(self):
        """The next release, on GitHub: its commit, and the archive of its packages."""
        upstream, folder = self.root.with_name("upstream"), self.root.with_name("release")
        git(folder.parent, "clone", "-q", str(self.root), str(upstream))
        git(upstream, "config", "uploadpack.allowAnySHA1InWant", "true")
        git(self.root, "remote", "add", "origin", str(upstream))
        git(self.root, "fetch", "-q")
        git(self.root, "branch", "-q", "--set-upstream-to=origin/master")
        source = upstream / "modules/addons/camera/camera/node.py"
        source.write_text("released")
        git(upstream, "add", ".")
        git(upstream, "commit", "-qm", "next")
        folder.mkdir()
        files = {"commit": git(upstream, "rev-parse", "HEAD"), "pixi.toml": WORKSPACE, "pixi.lock": "next"}
        with tarfile.open(folder / "lucy-prebuilt.tar.gz", "w:gz") as archive:
            for name, text in files.items():
                (folder / name).write_text(text)
                archive.add(folder / name, name)
        source.write_text("not released yet")
        git(upstream, "commit", "-qam", "after")
        self.env["LUCY_RELEASE"] = folder.as_uri()
        return folder
