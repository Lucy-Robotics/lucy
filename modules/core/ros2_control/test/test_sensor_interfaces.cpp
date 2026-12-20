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

/// @file test_sensor_interfaces.cpp
/// @brief The sensor interface names and their place in the shared sensor block.

#include <optional>
#include <set>
#include <string>

#include <gtest/gtest.h>

#include "sensor_interfaces.hpp"

using lucy_ros2_control::kSensorInputs;
using lucy_ros2_control::sensor_value_index;

TEST(SensorInterfaces, InputsComeFirstInOrder)
{
  for (std::size_t i = 0; i < kSensorInputs; ++i) {
    EXPECT_EQ(sensor_value_index("input_" + std::to_string(i)), i);
  }
}

TEST(SensorInterfaces, VoltageCurrentAndTemperatureFollowTheInputs)
{
  EXPECT_EQ(sensor_value_index("voltage"), kSensorInputs);
  EXPECT_EQ(sensor_value_index("current"), kSensorInputs + 1);
  EXPECT_EQ(sensor_value_index("temperature"), kSensorInputs + 2);
}

TEST(SensorInterfaces, EveryNameHasItsOwnSlotInsideTheSharedBlock)
{
  std::set<std::size_t> slots;
  for (const char * name :
    {"input_0", "input_1", "input_2", "input_3", "input_4", "input_5", "voltage", "current",
      "temperature"})
  {
    const auto index = sensor_value_index(name);
    ASSERT_TRUE(index.has_value()) << name;
    EXPECT_LT(*index, ActuatorSharedState::kSensorValues) << name;
    slots.insert(*index);
  }
  EXPECT_EQ(slots.size(), ActuatorSharedState::kSensorValues);
}

TEST(SensorInterfaces, UnknownOrOutOfRangeNamesAreRejected)
{
  for (const char * name : {"", "input", "input_", "input_6", "input_9", "input_10", "input_a",
      "Voltage", "position", "effort"})
  {
    EXPECT_EQ(sensor_value_index(name), std::nullopt) << name;
  }
}
