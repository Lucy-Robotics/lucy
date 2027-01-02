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

from drive_lock import drive_live
from drive_lock import DRIVE_TIMEOUT
from drive_lock import LOCK_TIMEOUT


def test_a_fresh_command_under_an_open_lock_drives():
    assert drive_live(10.0, 9.95, 9.95)


def test_nothing_drives_before_the_first_command_or_unlock():
    assert not drive_live(10.0, None, 9.95)
    assert not drive_live(10.0, 9.95, None)


def test_the_car_stops_when_the_lock_is_no_longer_refreshed():
    assert not drive_live(10.0, 10.0, 10.0 - LOCK_TIMEOUT - 0.01)


def test_the_car_stops_when_commands_stop():
    assert not drive_live(10.0, 10.0 - DRIVE_TIMEOUT - 0.01, 10.0)
