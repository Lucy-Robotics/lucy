cmake_minimum_required(VERSION 3.28)
project(so_arm101_7v4_urdf NONE)

find_package(ament_cmake REQUIRED)
find_package(Python3 REQUIRED COMPONENTS Interpreter)

# Named after the package: the launch files read their robot from their folder.
set(robot "${CMAKE_CURRENT_BINARY_DIR}/variant/${PROJECT_NAME}")
execute_process(
  COMMAND "${Python3_EXECUTABLE}" -m lucy_config_generator.robot_variant
    "${CMAKE_CURRENT_SOURCE_DIR}" "${robot}"
  OUTPUT_VARIABLE inputs
  COMMAND_ERROR_IS_FATAL ANY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${inputs})

install(DIRECTORY "${robot}/" DESTINATION share/${PROJECT_NAME})

ament_package()
