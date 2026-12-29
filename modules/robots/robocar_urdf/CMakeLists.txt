cmake_minimum_required(VERSION 3.28)
project(robocar_urdf)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY launch config description
  DESTINATION share/${PROJECT_NAME}/
)

install(
  PROGRAMS scripts/robocar_emulator.py scripts/wheel_kinematics.py scripts/drive_lock.py
  DESTINATION lib/${PROJECT_NAME}
)

if(BUILD_TESTING)
  set(ament_cmake_flake8_CONFIG_FILE "${CMAKE_CURRENT_SOURCE_DIR}/ament_flake8.ini")
  find_package(ament_cmake_pytest REQUIRED)
  find_package(ament_lint_auto REQUIRED)
  # No C++ sources in this package; uncrustify/cppcheck often missing on RoboStack.
  set(AMENT_LINT_AUTO_EXCLUDE
    ament_cmake_uncrustify
    ament_cmake_cppcheck
    ament_cmake_cpplint
  )
  ament_lint_auto_find_test_dependencies()
  ament_add_pytest_test(xacro_smoke test/test_xacro_smoke.py
    TIMEOUT 180
    ENV
      "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
  )
  ament_add_pytest_test(wheel_kinematics test/test_wheel_kinematics.py
    ENV
      "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
    APPEND_ENV PYTHONPATH="${CMAKE_CURRENT_SOURCE_DIR}/scripts"
  )
  ament_add_pytest_test(webcam_launch test/test_webcam_launch.py
    ENV
      "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
  )
  ament_add_pytest_test(drive_lock test/test_drive_lock.py
    ENV
      "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
    APPEND_ENV PYTHONPATH="${CMAKE_CURRENT_SOURCE_DIR}/scripts"
  )
endif()

ament_package()
