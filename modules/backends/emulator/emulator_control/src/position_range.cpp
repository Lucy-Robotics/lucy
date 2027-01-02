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

#include "lucy_emulator_control/position_range.hpp"

#include <algorithm>
#include <stdexcept>
#include <string>

#include "hardware_interface/lexical_casts.hpp"
#include "hardware_interface/types/hardware_interface_type_values.hpp"

namespace lucy_emulator_control
{

namespace
{

double bound(const std::string & text, double unset)
{
  return text.empty() ? unset : hardware_interface::stod(text);
}

}  // namespace

std::optional<PositionRange> position_range(const hardware_interface::ComponentInfo & joint)
{
  const auto position = std::find_if(
    joint.command_interfaces.begin(), joint.command_interfaces.end(),
    [](const hardware_interface::InterfaceInfo & info) {
      return info.name == hardware_interface::HW_IF_POSITION;
    });
  PositionRange range;
  if (position == joint.command_interfaces.end()) {
    return range;
  }
  try {
    range.min = bound(position->min, range.min);
    range.max = bound(position->max, range.max);
  } catch (const std::invalid_argument &) {
    return std::nullopt;
  }
  if (!(range.min <= range.max)) {
    return std::nullopt;
  }
  return range;
}

}  // namespace lucy_emulator_control
