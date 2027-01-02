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

LOCK_TIMEOUT = 0.1
DRIVE_TIMEOUT = 0.2


def drive_live(now: float, drive_at: float | None, unlocked_at: float | None) -> bool:
    return (
        drive_at is not None
        and unlocked_at is not None
        and now - drive_at <= DRIVE_TIMEOUT
        and now - unlocked_at <= LOCK_TIMEOUT
    )
