cmake_minimum_required(VERSION 3.28)
project(lucy_linux_bridge NONE)

find_package(ament_cmake REQUIRED)
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/lucy_cargo.cmake)

lucy_cargo_firmware(BIN linux-bridge)

ament_package()
