# r2r generates its message types again when the environment changes, never when a message does.
file(GLOB interfaces ${CMAKE_CURRENT_LIST_DIR}/../../msgs/*/*.msg ${CMAKE_CURRENT_LIST_DIR}/../../msgs/*/*.srv
  ${CMAKE_CURRENT_LIST_DIR}/../../msgs/*/*.action)
set(messages "")
foreach(interface IN LISTS interfaces)
  file(SHA256 ${interface} hash)
  string(APPEND messages "${hash} ${interface}\n")
endforeach()
set(stamp ${TARGET_DIR}/lucy_msgs.sha256)
set(built "")
if(EXISTS ${stamp})
  file(READ ${stamp} built)
endif()
if(NOT messages STREQUAL built)
  execute_process(
    COMMAND ${CARGO} clean --release -p r2r -p r2r_actions -p r2r_msg_gen --target-dir ${TARGET_DIR}
    WORKING_DIRECTORY ${SOURCE_DIR}
    COMMAND_ERROR_IS_FATAL ANY)
  file(WRITE ${stamp} "${messages}")
endif()

execute_process(
  COMMAND ${CARGO} build --release --features ros --target-dir ${TARGET_DIR}
  WORKING_DIRECTORY ${SOURCE_DIR}
  RESULT_VARIABLE result)
if(NOT result EQUAL 0)
  message(FATAL_ERROR "${SOURCE_DIR} did not build, see the cargo error above (r2r needs libclang).")
endif()
