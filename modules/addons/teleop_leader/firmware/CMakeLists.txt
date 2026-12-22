cmake_minimum_required(VERSION 3.28)
project(lucy_leader_firmware NONE)

find_package(ament_cmake REQUIRED)
include(${CMAKE_CURRENT_SOURCE_DIR}/../../../backends/hardware/cmake/lucy_cargo.cmake)

lucy_cargo_firmware(BIN leader-firmware)

ament_package()
