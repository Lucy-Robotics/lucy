cmake_minimum_required(VERSION 3.28)
project(lucy_emulator_control)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(hardware_interface REQUIRED)
find_package(pluginlib REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_lifecycle REQUIRED)

add_library(lucy_emulator_control SHARED
  src/emulator_system.cpp
  src/position_range.cpp
)
set_target_properties(lucy_emulator_control PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)
target_include_directories(lucy_emulator_control PUBLIC
  $<BUILD_INTERFACE:${PROJECT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include/lucy_emulator_control>
)
target_link_libraries(lucy_emulator_control PUBLIC
  hardware_interface::hardware_interface
  pluginlib::pluginlib
  rclcpp::rclcpp
  rclcpp_lifecycle::rclcpp_lifecycle
)
if(APPLE)
  target_link_options(lucy_emulator_control PRIVATE "LINKER:-dead_strip_dylibs")
endif()

pluginlib_export_plugin_description_file(hardware_interface lucy_emulator_control.xml)

install(DIRECTORY include/ DESTINATION include/lucy_emulator_control)
install(TARGETS lucy_emulator_control
  EXPORT export_lucy_emulator_control
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)

if(BUILD_TESTING)
  set(AMENT_LINT_AUTO_EXCLUDE ament_cmake_cpplint)
  if(APPLE OR WIN32)
    list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_uncrustify ament_cmake_cppcheck)
  endif()
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()

  if(NOT APPLE)
    find_package(ament_cmake_gtest REQUIRED)
    ament_add_gtest(test_position_echo test/test_position_echo.cpp)
    target_include_directories(test_position_echo PRIVATE ${PROJECT_SOURCE_DIR}/include)

    ament_add_gtest(test_position_range test/test_position_range.cpp)
    target_link_libraries(test_position_range lucy_emulator_control)

    ament_add_gtest(test_emulator_system test/test_emulator_system.cpp)
    target_link_libraries(test_emulator_system lucy_emulator_control)
  endif()
endif()

ament_package()
