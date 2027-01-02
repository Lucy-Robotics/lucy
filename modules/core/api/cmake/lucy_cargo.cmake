set(LUCY_CARGO_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/cargo_build.cmake)

function(lucy_install_cargo_binary)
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
  if(LINUX AND DEFINED ENV{CONDA_PREFIX} AND EXISTS "$ENV{CONDA_PREFIX}/bin/gcc")
    # conda-forge's libclang comes without clang's own headers (stdbool.h): bindgen takes GCC's.
    set(gcc "$ENV{CONDA_PREFIX}/bin/gcc")
    execute_process(COMMAND ${gcc} -print-file-name=include
      OUTPUT_VARIABLE headers OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    execute_process(COMMAND ${gcc} -print-sysroot
      OUTPUT_VARIABLE sysroot OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    list(APPEND cargo_env "LIBCLANG_PATH=$ENV{CONDA_PREFIX}/lib"
      "BINDGEN_EXTRA_CLANG_ARGS=--sysroot=${sysroot} -isystem ${headers}")
  endif()
  find_program(CARGO_EXECUTABLE cargo HINTS ${hints})
  if(NOT CARGO_EXECUTABLE)
    message(FATAL_ERROR "${PROJECT_NAME} needs cargo: run 'pixi run rust-setup', then rebuild.")
  endif()
  if(WIN32)
    set(suffix .exe)
  endif()
  set(target_dir ${CMAKE_BINARY_DIR}/cargo)
  add_custom_target(cargo_build ALL
    ${cargo_env} ${CMAKE_COMMAND}
      -DCARGO=${CARGO_EXECUTABLE} -DTARGET_DIR=${target_dir} -DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}
      -P ${LUCY_CARGO_SCRIPT}
    VERBATIM)
  foreach(binary ${ARGN})
    install(PROGRAMS ${target_dir}/release/${binary}${suffix} DESTINATION lib/${PROJECT_NAME})
  endforeach()
endfunction()
