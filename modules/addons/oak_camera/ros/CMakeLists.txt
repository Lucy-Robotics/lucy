cmake_minimum_required(VERSION 3.28)
project(lucy_oak_camera)

find_package(ament_cmake REQUIRED)

install(PROGRAMS
  scripts/depth_colorizer.py
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY
  launch
  config
  DESTINATION share/${PROJECT_NAME}/
)

if(BUILD_TESTING)
  set(ament_cmake_flake8_CONFIG_FILE "${CMAKE_CURRENT_SOURCE_DIR}/ament_flake8.ini")
  find_package(ament_lint_auto REQUIRED)
  find_package(ament_cmake_pytest REQUIRED)
  ament_lint_auto_find_test_dependencies()

  ament_add_pytest_test(test_depth_colorizer test/test_depth_colorizer.py
    TIMEOUT 60
    PYTHON_EXECUTABLE "${PYTHON3_EXECUTABLE}"
  )
  ament_add_pytest_test(test_oak_params test/test_oak_params.py
    TIMEOUT 60
    PYTHON_EXECUTABLE "${PYTHON3_EXECUTABLE}"
  )
endif()

ament_package()
