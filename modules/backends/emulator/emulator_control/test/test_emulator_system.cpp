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

#include <memory>
#include <string>

#include <gtest/gtest.h>

#include "hardware_interface/resource_manager.hpp"
#include "rclcpp/clock.hpp"
#include "rclcpp/logger.hpp"
#include "rclcpp/time.hpp"

namespace
{
const char kUrdf[] =
  R"(<?xml version="1.0"?>
<robot name="emulated">
  <link name="base"/>
  <link name="arm"/>
  <link name="tip"/>
  <joint name="j0" type="revolute">
    <parent link="base"/>
    <child link="arm"/>
    <axis xyz="0 0 1"/>
    <limit lower="-3.0" upper="3.0" effort="1" velocity="10"/>
  </joint>
  <joint name="passive" type="revolute">
    <parent link="arm"/>
    <child link="tip"/>
    <axis xyz="0 0 1"/>
    <limit lower="-3.0" upper="3.0" effort="1" velocity="10"/>
  </joint>
  <ros2_control name="emulated_bus" type="system">
    <hardware>
      <plugin>lucy_emulator_control/EmulatorSystem</plugin>
    </hardware>
    <joint name="j0">
      <command_interface name="torque_enable"/>
      <command_interface name="position">
        <param name="min">-0.5</param>
        <param name="max">1.0</param>
      </command_interface>
      <state_interface name="position"/>
      <state_interface name="temperature"/>
      <state_interface name="effort"/>
      <state_interface name="current"/>
      <state_interface name="load"/>
    </joint>
    <joint name="passive">
      <state_interface name="position"/>
    </joint>
  </ros2_control>
</robot>
)";

class EmulatorSystemTest : public ::testing::Test
{
protected:
  EmulatorSystemTest()
  : manager_(
      kUrdf, std::make_shared<rclcpp::Clock>(), rclcpp::get_logger("test_emulator_system"), true)
  {
  }

  void command_position(double value)
  {
    auto command = manager_.claim_command_interface("j0/position");
    ASSERT_TRUE(command.set_value(value));
  }

  double state(const std::string & name, const std::string & joint = "j0")
  {
    manager_.read(rclcpp::Time(0, 0), rclcpp::Duration(0, 0));
    auto loaned = manager_.claim_state_interface(joint + "/" + name);
    return loaned.get_optional().value();
  }

  hardware_interface::ResourceManager manager_;
};
}  // namespace

TEST_F(EmulatorSystemTest, ExportsEveryInterfaceTheTemplateDeclares)
{
  for (const auto & name : {"position", "torque_enable"}) {
    EXPECT_TRUE(manager_.command_interface_exists(std::string("j0/") + name)) << name;
  }
  for (const auto & name : {"position", "temperature", "effort", "current", "load"}) {
    EXPECT_TRUE(manager_.state_interface_exists(std::string("j0/") + name)) << name;
  }
}

TEST_F(EmulatorSystemTest, StartsAtAFinitePositionBeforeAnyCommand)
{
  EXPECT_DOUBLE_EQ(state("position"), 0.0);
}

TEST_F(EmulatorSystemTest, ReportsTheCommandedPosition)
{
  command_position(0.25);
  EXPECT_DOUBLE_EQ(state("position"), 0.25);
}

TEST_F(EmulatorSystemTest, ClampsTheCommandToTheInterfaceLimits)
{
  command_position(2.0);
  EXPECT_DOUBLE_EQ(state("position"), 1.0);
  command_position(-2.0);
  EXPECT_DOUBLE_EQ(state("position"), -0.5);
}

TEST_F(EmulatorSystemTest, TelemetryStatesStayAtZero)
{
  command_position(0.25);
  for (const auto & name : {"temperature", "effort", "current", "load"}) {
    EXPECT_DOUBLE_EQ(state(name), 0.0) << name;
  }
}

TEST_F(EmulatorSystemTest, JointWithoutPositionCommandHoldsAFinitePosition)
{
  EXPECT_DOUBLE_EQ(state("position", "passive"), 0.0);
}
