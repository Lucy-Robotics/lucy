#!/usr/bin/env python3
"""Fill public/ for the film: fonts, robots and music from this repo, clips from a folder of footage.

python3 media.py <folder with panel.mp4, real.mp4, feel.mp4, hand.mp4 and leader.mp4>
Needs the Pixi environment for xacro: run it with `pixi run python docs/video/media.py <folder>`.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PUBLIC = HERE / "public"
MESHES = {"so_arm101_urdf": "stl/full", "inmoov_urdf": "dae/light", "inmoov_i2_urdf": "light"}


def robot(name: str, folder: str) -> None:
    description = REPO / "modules" / "robots" / name / "description"
    xacro = next((description / "urdf").glob("*.urdf.xacro"))
    urdf = subprocess.run(["xacro", str(xacro), f"base_path:={description}"],
                          cwd=xacro.parent, capture_output=True, text=True, check=True).stdout
    urdf = re.sub(r"<(collision|gazebo).*?</\1>", "", urdf, flags=re.S)
    urdf = re.sub(r'filename="file://[^"]*/([^/"]+)"', r'filename="\1.glb"', urdf)
    target = PUBLIC / "robots" / name
    target.mkdir(parents=True, exist_ok=True)
    for mesh in sorted(set(re.findall(r'filename="([^"]+)"', urdf))):
        shutil.copy(description / "robot_description" / "meshes" / folder / mesh, target)
    (PUBLIC / "robots" / f"{name}.urdf").write_text(urdf, encoding="utf-8")


def main() -> None:
    clips = Path(sys.argv[1])
    for folder in ("clips", "fonts"):
        (PUBLIC / folder).mkdir(parents=True, exist_ok=True)
    for clip in ("panel", "real", "feel", "hand", "leader"):
        shutil.copy(clips / f"{clip}.mp4", PUBLIC / "clips")
    for weight in ("Medium", "Bold"):
        shutil.copy(REPO / "apps" / "windows" / "assets" / "fonts" / f"IBMPlexMono-{weight}.ttf", PUBLIC / "fonts")
    for name, folder in MESHES.items():
        robot(name, folder)
    subprocess.run([sys.executable, str(HERE / "music.py"), str(PUBLIC / "music.wav")], check=True)


if __name__ == "__main__":
    main()
