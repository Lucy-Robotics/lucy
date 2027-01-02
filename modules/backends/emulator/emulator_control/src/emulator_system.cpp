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

#include "lucy_emulator_control/emulator_system.hpp"

#include <algorithm>

#include "hardware_interface/types/hardware_interface_type_values.hpp"
#include "lucy_emulator_control/position_range.hpp"
#include "rclcpp/logging.hpp"

namespace lucy_emulator_control
{

namespace
{

bool declares(
  const std::vector<hardware_interface::InterfaceInfo> & interfaces, const std::string & name)
{
  return std::any_of(
    interfaces.begin(), interfaces.end(),
    [&name](const hardware_interface::InterfaceInfo & info) {return info.name == name;});
}

}  // namespace

hardware_interface::CallbackReturn EmulatorSystem::on_init(
  const hardware_interface::HardwareComponentInterfaceParams & params)
{
  if (SystemInterface::on_init(params) != hardware_interface::CallbackReturn::SUCCESS) {
    return hardware_interface::CallbackReturn::ERROR;
  }
  joints_.clear();
  idle_states_.clear();
  for (const auto & joint : info_.joints) {
    for (const auto & state : joint.state_interfaces) {
      if (state.name != hardware_interface::HW_IF_POSITION) {
        idle_states_.push_back(joint.name + "/" + state.name);
      }
    }
    if (!declares(joint.state_interfaces, hardware_interface::HW_IF_POSITION)) {
      continue;
    }
    const auto range = position_range(joint);
    if (!range) {
      RCLCPP_ERROR(
        get_logger(), "Joint '%s': invalid min/max on its position command interface.",
        joint.name.c_str());
      return hardware_interface::CallbackReturn::ERROR;
    }
    joints_.push_back(
      {joint.name + "/" + hardware_interface::HW_IF_POSITION, *range,
        declares(joint.command_interfaces, hardware_interface::HW_IF_POSITION)});
  }
  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn EmulatorSystem::on_configure(const rclcpp_lifecycle::State &)
{
  for (const auto & joint : joints_) {
    set_state(joint.position, start_position(get_state(joint.position), joint.range));
  }
  for (const auto & state : idle_states_) {
    set_state(state, 0.0);
  }
  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::return_type EmulatorSystem::read(
  const rclcpp::Time &, const rclcpp::Duration &)
{
  for (const auto & joint : joints_) {
    if (!joint.commanded) {
      continue;
    }
    set_state(
      joint.position,
      echo_position(get_command(joint.position), get_state(joint.position), joint.range));
  }
  return hardware_interface::return_type::OK;
}

hardware_interface::return_type EmulatorSystem::write(
  const rclcpp::Time &, const rclcpp::Duration &)
{
  return hardware_interface::return_type::OK;
}

}  // namespace lucy_emulator_control

#include "pluginlib/class_list_macros.hpp"
PLUGINLIB_EXPORT_CLASS(lucy_emulator_control::EmulatorSystem, hardware_interface::SystemInterface)
