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

#include <cmath>
#include <string>

#include <gtest/gtest.h>

#include "hardware_interface/hardware_info.hpp"
#include "lucy_emulator_control/position_range.hpp"

using hardware_interface::ComponentInfo;
using hardware_interface::InterfaceInfo;
using lucy_emulator_control::position_range;

namespace
{
ComponentInfo joint_with_position(const std::string & min, const std::string & max)
{
  InterfaceInfo position;
  position.name = "position";
  position.min = min;
  position.max = max;
  InterfaceInfo torque;
  torque.name = "torque_enable";
  torque.min = "5";
  ComponentInfo joint;
  joint.name = "j0";
  joint.command_interfaces = {torque, position};
  return joint;
}
}  // namespace

TEST(PositionRange, ReadsMinAndMaxOfThePositionCommand)
{
  const auto range = position_range(joint_with_position("-0.5", "1.5"));
  ASSERT_TRUE(range);
  EXPECT_DOUBLE_EQ(range->min, -0.5);
  EXPECT_DOUBLE_EQ(range->max, 1.5);
}

TEST(PositionRange, MissingBoundsLeaveTheRangeOpen)
{
  const auto range = position_range(joint_with_position("", ""));
  ASSERT_TRUE(range);
  EXPECT_TRUE(std::isinf(range->min) && range->min < 0);
  EXPECT_TRUE(std::isinf(range->max) && range->max > 0);
}

TEST(PositionRange, RejectsANonNumericBound)
{
  EXPECT_FALSE(position_range(joint_with_position("low", "1")));
}

TEST(PositionRange, RejectsAMinimumAboveTheMaximum)
{
  EXPECT_FALSE(position_range(joint_with_position("2", "1")));
}

TEST(PositionRange, JointWithoutPositionCommandIsUnbounded)
{
  ComponentInfo joint;
  joint.name = "j0";
  const auto range = position_range(joint);
  ASSERT_TRUE(range);
  EXPECT_TRUE(std::isinf(range->max));
}
