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

#ifndef LUCY_EMULATOR_CONTROL__POSITION_ECHO_HPP_
#define LUCY_EMULATOR_CONTROL__POSITION_ECHO_HPP_

#include <algorithm>
#include <cmath>
#include <limits>

namespace lucy_emulator_control
{

struct PositionRange
{
  double min = -std::numeric_limits<double>::infinity();
  double max = std::numeric_limits<double>::infinity();

  double clamp(double value) const {return std::clamp(value, min, max);}
};

inline double echo_position(double command, double last, const PositionRange & range)
{
  return std::isfinite(command) ? range.clamp(command) : last;
}

inline double start_position(double initial, const PositionRange & range)
{
  return range.clamp(std::isfinite(initial) ? initial : 0.0);
}

}  // namespace lucy_emulator_control

#endif  // LUCY_EMULATOR_CONTROL__POSITION_ECHO_HPP_
