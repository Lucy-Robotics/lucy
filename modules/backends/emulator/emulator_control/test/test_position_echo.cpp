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

#include <limits>

#include <gtest/gtest.h>

#include "lucy_emulator_control/position_echo.hpp"

using lucy_emulator_control::echo_position;
using lucy_emulator_control::PositionRange;
using lucy_emulator_control::start_position;

namespace
{
const double kNaN = std::numeric_limits<double>::quiet_NaN();
const double kInf = std::numeric_limits<double>::infinity();
const PositionRange kRange{-1.0, 2.0};
}  // namespace

TEST(PositionEcho, ReportsACommandWithinTheRange)
{
  EXPECT_DOUBLE_EQ(echo_position(0.5, 0.0, kRange), 0.5);
}

TEST(PositionEcho, ClampsACommandAboveTheMaximum)
{
  EXPECT_DOUBLE_EQ(echo_position(3.0, 0.0, kRange), 2.0);
}

TEST(PositionEcho, ClampsACommandBelowTheMinimum)
{
  EXPECT_DOUBLE_EQ(echo_position(-5.0, 0.0, kRange), -1.0);
}

TEST(PositionEcho, KeepsTheLastPositionOnANaNCommand)
{
  EXPECT_DOUBLE_EQ(echo_position(kNaN, 1.5, kRange), 1.5);
}

TEST(PositionEcho, KeepsTheLastPositionOnAnInfiniteCommand)
{
  EXPECT_DOUBLE_EQ(echo_position(kInf, 1.5, kRange), 1.5);
}

TEST(PositionEcho, UnboundedRangeReportsAnyFiniteCommand)
{
  EXPECT_DOUBLE_EQ(echo_position(1e6, 0.0, PositionRange{}), 1e6);
}

TEST(StartPosition, StartsAtZeroWithoutAnInitialValue)
{
  EXPECT_DOUBLE_EQ(start_position(kNaN, kRange), 0.0);
}

TEST(StartPosition, StartsInsideARangeThatExcludesZero)
{
  EXPECT_DOUBLE_EQ(start_position(kNaN, PositionRange{0.5, 1.0}), 0.5);
}

TEST(StartPosition, ClampsAnInitialValueOutsideTheRange)
{
  EXPECT_DOUBLE_EQ(start_position(9.0, kRange), 2.0);
}
