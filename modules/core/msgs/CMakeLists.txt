cmake_minimum_required(VERSION 3.28)
project(lucy_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(action_msgs REQUIRED)
find_package(builtin_interfaces REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/RawSensor.msg"
  "action/ConfigurePipeline.action"
  "action/MoveJoints.action"
  "srv/GetInt.srv"
  "srv/PlanMove.srv"
  "srv/ClientControl.srv"
  "srv/ControlLock.srv"
  "srv/CalibrationCommand.srv"
  "srv/GetHardwareIdentity.srv"
  "srv/ListConfigs.srv"
  "srv/GetConfig.srv"
  "srv/GetMesh.srv"
  "srv/SaveConfig.srv"
  "srv/ActivateConfig.srv"
  "srv/DeleteConfig.srv"
  DEPENDENCIES action_msgs builtin_interfaces
)

ament_package()

if(APPLE)
  install(CODE "execute_process(
    COMMAND bash ${CMAKE_CURRENT_SOURCE_DIR}/../../../installer/macos/link_workspace_libs.sh
    COMMAND_ERROR_IS_FATAL ANY)")
endif()
