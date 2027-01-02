cmake_minimum_required(VERSION 3.28)
project(lucy_feetech NONE)

find_package(ament_cmake REQUIRED)

# lucy_config_generator reads the actuators of every installed driver from this index.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS actuators.yaml)
ament_index_register_resource(lucy_actuators CONTENT_FILE actuators.yaml)

ament_package()
