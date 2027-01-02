cmake_minimum_required(VERSION 3.28)
project(lucy_api NONE)

find_package(ament_cmake REQUIRED)
include(cmake/lucy_cargo.cmake)
lucy_install_cargo_binary(lucy-api lucy-panel)

ament_package()
