cmake_minimum_required(VERSION 3.28)
project(lucy_api NONE)

find_package(ament_cmake REQUIRED)

set(cargo_env ${CMAKE_COMMAND} -E env)
set(hints "")
if(DEFINED ENV{CARGO_HOME})
  list(APPEND hints "$ENV{CARGO_HOME}/bin")
endif()
if(DEFINED ENV{CONDA_PREFIX} AND EXISTS "$ENV{CONDA_PREFIX}/cargo/bin")
  list(APPEND hints "$ENV{CONDA_PREFIX}/cargo/bin")
  list(APPEND cargo_env "CARGO_HOME=$ENV{CONDA_PREFIX}/cargo" "RUSTUP_HOME=$ENV{CONDA_PREFIX}/rustup")
endif()
if(WIN32 AND DEFINED ENV{CONDA_PREFIX} AND EXISTS "$ENV{CONDA_PREFIX}/Library/bin/libclang.dll")
  list(APPEND cargo_env "LIBCLANG_PATH=$ENV{CONDA_PREFIX}/Library/bin")
endif()
find_program(CARGO_EXECUTABLE cargo HINTS ${hints})
if(NOT CARGO_EXECUTABLE)
  message(WARNING "lucy_api not built: cargo not found. Run 'pixi run firmware-setup', then rebuild.")
  ament_package()
  return()
endif()

set(target_dir ${CMAKE_BINARY_DIR}/cargo)
add_custom_target(cargo_build ALL
  ${cargo_env} ${CMAKE_COMMAND}
    -DCARGO=${CARGO_EXECUTABLE} -DTARGET_DIR=${target_dir} -DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}
    -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/cargo_build.cmake
  VERBATIM)
if(WIN32)
  set(executable lucy-api.exe)
else()
  set(executable lucy-api)
endif()
install(PROGRAMS ${target_dir}/release/${executable} DESTINATION lib/${PROJECT_NAME} OPTIONAL)

ament_package()
