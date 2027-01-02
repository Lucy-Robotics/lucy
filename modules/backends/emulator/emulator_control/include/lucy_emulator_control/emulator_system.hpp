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

#ifndef LUCY_EMULATOR_CONTROL__EMULATOR_SYSTEM_HPP_
#define LUCY_EMULATOR_CONTROL__EMULATOR_SYSTEM_HPP_

#include <string>
#include <vector>

#include "hardware_interface/system_interface.hpp"
#include "lucy_emulator_control/position_echo.hpp"

namespace lucy_emulator_control
{

class EmulatorSystem : public hardware_interface::SystemInterface
{
public:
  hardware_interface::CallbackReturn on_init(
    const hardware_interface::HardwareComponentInterfaceParams & params) override;

  hardware_interface::CallbackReturn on_configure(
    const rclcpp_lifecycle::State & previous_state) override;

  hardware_interface::return_type read(
    const rclcpp::Time & time, const rclcpp::Duration & period) override;

  hardware_interface::return_type write(
    const rclcpp::Time & time, const rclcpp::Duration & period) override;

private:
  struct EmulatedJoint
  {
    std::string position;
    PositionRange range;
    bool commanded;
  };

  std::vector<EmulatedJoint> joints_;
  std::vector<std::string> idle_states_;
};

}  // namespace lucy_emulator_control

#endif  // LUCY_EMULATOR_CONTROL__EMULATOR_SYSTEM_HPP_
