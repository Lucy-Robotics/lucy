execute_process(
  COMMAND ${CARGO} build --release --features ros --target-dir ${TARGET_DIR}
  WORKING_DIRECTORY ${SOURCE_DIR}
  RESULT_VARIABLE result)
if(NOT result EQUAL 0)
  message(FATAL_ERROR "${SOURCE_DIR} did not build, see the cargo error above (r2r needs libclang).")
endif()
