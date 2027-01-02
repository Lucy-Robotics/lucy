set(PROOT_SRC ${proot_SOURCE_DIR}/src)
set(PROOT_LOADER_ADDRESS 0x5400000000)

add_bundled_program(proot_loader ${PROOT_SRC}/loader/loader.c ${PROOT_SRC}/loader/assembly.S)
target_include_directories(proot_loader PRIVATE ${PROOT_SRC})
target_compile_definitions(proot_loader PRIVATE _GNU_SOURCE)
target_compile_options(proot_loader PRIVATE -O2 -g0 -fPIC -ffreestanding -fno-stack-protector)
target_link_options(proot_loader PRIVATE
    -static -nostdlib -no-pie LINKER:--build-id=none,-Ttext=${PROOT_LOADER_ADDRESS},--rosegment,--no-gc-sections,-z,noexecstack)

add_custom_command(OUTPUT loader-info.c
    COMMAND ${CMAKE_COMMAND} -DNM=${CMAKE_NM} -DLOADER=$<TARGET_FILE:proot_loader> -DOUTPUT=loader-info.c
        -P ${CMAKE_CURRENT_SOURCE_DIR}/proot_loader_info.cmake
    DEPENDS proot_loader proot_loader_info.cmake)

file(WRITE ${CMAKE_BINARY_DIR}/proot_config/build.h
    "#define VERSION \"5.1.107.105\"\n#define HAVE_PROCESS_VM\n#define HAVE_SECCOMP_FILTER\n")

file(GLOB_RECURSE PROOT_SOURCES ${PROOT_SRC}/*.c)
list(FILTER PROOT_SOURCES EXCLUDE REGEX "/src/(loader/|\\.check_|extension/(python|care)/|cli/care)")
add_bundled_program(proot ${PROOT_SOURCES} ${CMAKE_CURRENT_BINARY_DIR}/loader-info.c)
target_include_directories(proot PRIVATE ${CMAKE_BINARY_DIR}/proot_config ${PROOT_SRC})
target_compile_definitions(proot PRIVATE
    _GNU_SOURCE _FILE_OFFSET_BITS=64 ARG_MAX=131072 PROOT_UNBUNDLE_LOADER="/nonexistent")
target_compile_options(proot PRIVATE -O2 -w -include string.h)
target_link_libraries(proot PRIVATE talloc_static)
