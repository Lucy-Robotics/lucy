cmake_minimum_required(VERSION 3.28)
project(lucy_device_camera)

find_package(ament_cmake REQUIRED)

ament_index_register_resource(lucy_core_launches CONTENT "device_camera.launch.py")

install(DIRECTORY
  launch
  DESTINATION share/${PROJECT_NAME}/
)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)

  ament_add_pytest_test(test_device_camera_launch test/test_device_camera_launch.py
    TIMEOUT 60
    PYTHON_EXECUTABLE "${PYTHON3_EXECUTABLE}"
  )
endif()

ament_package()
