#!/usr/bin/env python3
# Copyright 2025-2027 Lucy Robotics Team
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
r"""
Apply a LeRobot follower calibration to the Lucy hardware config + URDF limits.

LeRobot's half-turn homing makes the pose you hold during calibration read as
tick 2048 (π rad on Lucy's 0–2π ↔ 0–4096 map). That pose is the URDF default
(joint 0). Lucy therefore stores:

* ``offset`` / ``default`` = π (servo-frame centre)
* ``limit_min`` / ``limit_max`` = travel window in servo-frame radians
* URDF ``lower`` / ``upper`` = the same window mapped to joint space:
  ``joint = (servo - offset) * direction * scale``

The hardware interface maps joint commands → servo with the inverse, and
publishes joint_states in joint space so the 3D view matches the real arm.

Usage (from the repo root)::

    modules/robots/so_arm101_urdf/scripts/apply_lerobot_calibration.py \\
        ~/.cache/huggingface/lerobot/calibration/robots/so_follower/<arm>.json

Writes ``configs/my_custom_so101_config.yaml`` in the hardware config directory
(``$LUCY_CONFIG_DIR``, else ``~/.local/share/lucy/robots/so_arm101_urdf/hardware``;
see ``lucy_config_generator.data_dir``), starting from the package's
``config/robot_definition.yaml``, and makes it ``active.yaml`` (its ``meta:`` block
names the preset). The joint limits follow at the next launch, when
``~/.cache/lucy`` is regenerated from ``active.yaml``. The package's files are left
untouched. Override the name with ``--preset-name``.

    ... cal.json --dry-run
    ... cal.json --config path/to/other.yaml
"""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from lucy_calibration import rules as _rules
except ImportError:  # Unsourced checkout: the packages live in the repo's modules/core/.
    for _folder in ('calibration', 'config_generator', 'config_store'):
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'core' / _folder))
    from lucy_calibration import rules as _rules
from lucy_config_generator import data_dir as _data_dir  # noqa: E402
from lucy_config_generator import limits as _limits  # noqa: E402
from lucy_config_generator.file_lock import LockBusy  # noqa: E402
from lucy_config_store import seeding as _seeding  # noqa: E402

from apply_lerobot_calibration_apply import run  # noqa: E402 (needs the path fix above)
from apply_lerobot_calibration_cli import build_parser  # noqa: E402
from apply_lerobot_calibration_io import now as _now  # noqa: E402
from apply_lerobot_calibration_io import written_configs_locked  # noqa: E402

CalibrationError = _rules.CalibrationError
apply_to_file = _rules.apply_to_file
apply_updates = _rules.apply_updates
apply_urdf_limits = _rules.apply_urdf_limits
homing_offsets_by_actuator = _rules.homing_offsets_by_actuator
load_calibration = _rules.load_calibration
plan = _rules.plan
sensor_updates = _rules.sensor_updates
servo_window_to_joint_limits = _limits.servo_window_to_joint_limits
set_calibration_block = _rules.set_calibration_block
ticks_to_radians = _rules.ticks_to_radians

CENTRE_TICKS = _rules.CENTRE_TICKS
TICKS_PER_TURN = _rules.TICKS_PER_TURN

DEFAULT_PRESET_NAME = 'my_custom_so101_config'
PACKAGE_NAME = 'so_arm101_urdf'
STOCK_PRESET_NAME = 'default'


def main(argv: list[str] | None = None) -> int:
    """Apply the calibration named on the command line, or report why it cannot be."""
    parser = build_parser(DEFAULT_PRESET_NAME, STOCK_PRESET_NAME)
    args = parser.parse_args(argv)

    package_root = Path(__file__).resolve().parents[1]
    hardware_dir = _data_dir.resolve_config_dir(PACKAGE_NAME)
    try:
        if not args.dry_run:
            _seeding.prepare_config_dir(PACKAGE_NAME, package_root)
        with written_configs_locked(args, hardware_dir):
            return run(
                args,
                package_root,
                _now(),
                STOCK_PRESET_NAME,
                args.urdf,
                hardware_dir=hardware_dir,
                robot_package=PACKAGE_NAME,
            )
    except LockBusy as busy:
        print(f'error: {busy}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
