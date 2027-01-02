"""The Control Panel of this clone: the one of the packages, already built, or Vite, which shows each change."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
import place  # noqa: E402

subprocess.run([sys.executable, str(place.ROOT / "installer" / "module_sizes.py")])
command = ["yarn", "dev"]
if place.uses_packages():
    from prebuilt import panel_build

    panel_build.show_installed_modules()
    os.environ["LUCY_PANEL_DIR"] = str(panel_build.folder())
    command = ["ros2", "run", "lucy_api", "lucy-panel"]
if os.name == "nt":  # execvp would end this process, and lucyd stops what a unit leaves behind.
    sys.exit(subprocess.call([shutil.which(command[0]), *command[1:]]))
os.execvp(command[0], command)
