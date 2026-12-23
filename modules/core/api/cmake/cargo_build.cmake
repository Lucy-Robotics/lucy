# r2r generates the message types at compile time, and cargo does not see lucy_msgs change.
file(TO_CMAKE_PATH "$ENV{AMENT_PREFIX_PATH}" prefixes)
set(interfaces "")
foreach(prefix IN LISTS prefixes)
  file(GLOB found
    "${prefix}/share/lucy_msgs/msg/*.msg"
    "${prefix}/share/lucy_msgs/srv/*.srv"
    "${prefix}/share/lucy_msgs/action/*.action")
  list(APPEND interfaces ${found})
endforeach()
set(fingerprint "")
foreach(interface IN LISTS interfaces)
  file(SHA256 "${interface}" hash)
  string(APPEND fingerprint "${interface} ${hash}\n")
endforeach()
set(stamp "${TARGET_DIR}/lucy_msgs.stamp")
set(built_fingerprint "")
if(EXISTS "${stamp}")
  file(READ "${stamp}" built_fingerprint)
endif()
if(NOT fingerprint STREQUAL built_fingerprint)
  execute_process(
    COMMAND ${CARGO} clean --release --target-dir ${TARGET_DIR} -p r2r -p r2r_msg_gen -p r2r_actions
    WORKING_DIRECTORY ${SOURCE_DIR}
    COMMAND_ERROR_IS_FATAL ANY)
endif()

execute_process(
  COMMAND ${CARGO} build --release --features ros --target-dir ${TARGET_DIR}
  WORKING_DIRECTORY ${SOURCE_DIR}
  RESULT_VARIABLE result)
if(NOT result EQUAL 0)
  message(FATAL_ERROR "lucy_api did not build, see the cargo error above (r2r needs libclang).")
endif()
file(WRITE "${stamp}" "${fingerprint}")
