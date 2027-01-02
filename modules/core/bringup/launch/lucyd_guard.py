# Copyright 2026-2027 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""
Refuse the backends that lucyd runs: gazebo and hardware.

Hardware calibration (``hardware.calibration@``, ``hardware.calibrated@``) and the
``require_calibrated`` gate are lucyd units: ``ros2 launch`` starts none of them, so an
uncalibrated arm would stay drivable. Gazebo is a set of lucyd units too, from the world
to the controllers. No unit runs these launch files, so the refusal is unconditional.
"""

BACKENDS = ("emulator", "gazebo", "hardware")
LUCYD_STARTS = {
    "gazebo": (
        "`pixi run lucyctl -- start lucy.simulation@<robot_package>` (or "
        "lucy.simulation@<robot_package>:<world>, or Launch in lucy-tui)."
    ),
    "hardware": (
        "`pixi run lucyctl -- start <robot_package>.robot@<instance> --arg "
        "<robot_package>` (or Launch in lucy-tui). A robot package without its own "
        "units can use `hardware.robot@<instance> --arg <robot_package>`."
    ),
}


def refuse_lucyd_backend(backend: str, launch_file: str) -> None:
    """Raise RuntimeError when the backend runs under lucyd."""
    start = LUCYD_STARTS.get(backend)
    if start is None:
        return
    raise RuntimeError(
        f"{launch_file}: {backend} is not a lucy_bringup backend; start its lucyd "
        f"unit: {start}"
    )
