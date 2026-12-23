# Copyright 2026 Lucy Robotics Team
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
Refuse backend:=hardware: it is not a lucy_bringup backend.

Hardware calibration (``hardware.calibration@``, ``hardware.calibrated@``) and the
``require_calibrated`` gate are lucyd units. The ``ros2 launch`` path starts none of
them, so an uncalibrated arm would stay drivable. No lucyd unit runs these launch files
with hardware, so the refusal is unconditional.
"""

HARDWARE_START = (
    "`pixi run lucyctl -- start <robot_package>.robot@<instance> --arg <robot_package>` "
    "(or Launch in lucy-tui)"
)


def refuse_hardware(backend: str, launch_file: str) -> None:
    """Raise RuntimeError when backend is hardware."""
    if backend != "hardware":
        return
    raise RuntimeError(
        f"{launch_file}: hardware is not a lucy_bringup backend; start the robot's "
        f"lucyd unit: {HARDWARE_START}. A robot package without its own units can use "
        "`hardware.robot@<instance> --arg <robot_package>`."
    )
