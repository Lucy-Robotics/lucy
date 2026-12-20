// Copyright 2026 Lucy Robotics Team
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

#ifndef LUCY_ROS2_CONTROL__SENSOR_INTERFACES_HPP_
#define LUCY_ROS2_CONTROL__SENSOR_INTERFACES_HPP_

#include <cstddef>
#include <optional>
#include <string_view>

#include "shared_memory_channel.hpp"

namespace lucy_ros2_control
{

/// Analog inputs of a board (Servo2040: six sensor inputs).
inline constexpr std::size_t kSensorInputs = 6;

static_assert(
  ActuatorSharedState::kSensorValues == kSensorInputs + 3,
  "the shared sensor block is the inputs, then voltage, current and temperature");

/// Index in the shared sensor block of a ``<sensor>`` state interface name:
/// ``input_0`` to ``input_5`` (volts), ``voltage``, ``current``, ``temperature``.
inline std::optional<std::size_t> sensor_value_index(std::string_view name)
{
  constexpr std::string_view kInputPrefix = "input_";
  if (name == "voltage") {
    return kSensorInputs;
  }
  if (name == "current") {
    return kSensorInputs + 1;
  }
  if (name == "temperature") {
    return kSensorInputs + 2;
  }
  const bool is_input = name.size() == kInputPrefix.size() + 1 &&
    name.starts_with(kInputPrefix);
  if (is_input) {
    const char digit = name.back();
    if (digit >= '0' && digit < static_cast<char>('0' + kSensorInputs)) {
      return static_cast<std::size_t>(digit - '0');
    }
  }
  return std::nullopt;
}

}  // namespace lucy_ros2_control

#endif  // LUCY_ROS2_CONTROL__SENSOR_INTERFACES_HPP_
