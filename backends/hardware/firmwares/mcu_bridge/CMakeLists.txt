cmake_minimum_required(VERSION 3.22)
project(lucy_mcu_bridge NONE)

find_package(ament_cmake REQUIRED)
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/lucy_cargo.cmake)

lucy_cargo_firmware(BIN mcu-bridge)

ament_package()
