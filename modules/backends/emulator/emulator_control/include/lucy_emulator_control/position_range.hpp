// Copyright 2026-2027 Lucy Robotics Team
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#ifndef LUCY_EMULATOR_CONTROL__POSITION_RANGE_HPP_
#define LUCY_EMULATOR_CONTROL__POSITION_RANGE_HPP_

#include <optional>

#include "hardware_interface/hardware_info.hpp"
#include "lucy_emulator_control/position_echo.hpp"

namespace lucy_emulator_control
{

std::optional<PositionRange> position_range(const hardware_interface::ComponentInfo & joint);

}  // namespace lucy_emulator_control

#endif  // LUCY_EMULATOR_CONTROL__POSITION_RANGE_HPP_
