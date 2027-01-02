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

// GENERATED from common/shm_layout.toml, DO NOT EDIT. Run: python modules/backends/hardware/scripts/generate_shm_layout.py

#ifndef LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_
#define LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_

#include <cstddef>
#include <cstdint>

namespace shm_layout
{
using Element = float;

constexpr std::uint32_t kLayoutVersion = 0xa22a5699;
constexpr std::size_t kCommandSeqOffset = 0;
constexpr std::size_t kLayoutVersionOffset = 8;
constexpr std::size_t kStateSeqOffset = 64;
constexpr std::size_t kHeartbeatOffset = 128;
constexpr std::size_t kMaxActuatorsOffset = 136;
constexpr std::size_t kLinkStateOffset = 140;
constexpr std::size_t kPayloadOffset = 144;

enum Column : std::size_t
{
  kCommands,
  kVelocities,
  kAccelerations,
  kTorqueEnabled,
  kPositions,
  kTemperatures,
  kEfforts,
  kCurrents,
  kLoads,
  kVoltages,
  kColumns
};
}  // namespace shm_layout

#endif  // LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_
