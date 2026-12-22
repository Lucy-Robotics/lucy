cmake_minimum_required(VERSION 3.28)
project(lucy_api NONE)

find_package(ament_cmake REQUIRED)

if(WIN32)
  message(STATUS "lucy_api not built: the ROS link is not built on Windows yet.")
  ament_package()
  return()
endif()

set(cargo_env ${CMAKE_COMMAND} -E env)
set(hints "")
if(DEFINED ENV{CARGO_HOME})
  list(APPEND hints "$ENV{CARGO_HOME}/bin")
endif()
if(DEFINED ENV{CONDA_PREFIX} AND EXISTS "$ENV{CONDA_PREFIX}/cargo/bin")
  list(APPEND hints "$ENV{CONDA_PREFIX}/cargo/bin")
  list(APPEND cargo_env "CARGO_HOME=$ENV{CONDA_PREFIX}/cargo" "RUSTUP_HOME=$ENV{CONDA_PREFIX}/rustup")
endif()
find_program(CARGO_EXECUTABLE cargo HINTS ${hints})
if(NOT CARGO_EXECUTABLE)
  message(WARNING "lucy_api not built: cargo not found. Run 'pixi run firmware-setup', then rebuild.")
  ament_package()
  return()
endif()

set(target_dir ${CMAKE_BINARY_DIR}/cargo)
string(REPLACE ";" " " cargo_command
  "${cargo_env};${CARGO_EXECUTABLE};build;--release;--features;ros;--target-dir;${target_dir}")
add_custom_target(cargo_build ALL
  sh -c "${cargo_command} || echo 'WARNING: lucy_api not built, see the cargo error above (r2r needs libclang).'"
  WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
  VERBATIM)
install(PROGRAMS ${target_dir}/release/lucy-api DESTINATION lib/${PROJECT_NAME} OPTIONAL)

ament_package()
