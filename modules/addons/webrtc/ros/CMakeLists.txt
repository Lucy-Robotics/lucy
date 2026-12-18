cmake_minimum_required(VERSION 3.28)
project(lucy_webrtc NONE)

find_package(ament_cmake REQUIRED)
include(../../../core/api/cmake/lucy_cargo.cmake)
lucy_install_cargo_binary(lucy-webrtc)
install(FILES resource/lucy_core_nodes
  DESTINATION share/ament_index/resource_index/lucy_core_nodes
  RENAME ${PROJECT_NAME})

ament_package()
