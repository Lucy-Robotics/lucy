cmake_minimum_required(VERSION 3.22)
project(lucy_native C ASM)
include(FetchContent)

FetchContent_Declare(proot
    URL https://github.com/termux/proot/archive/refs/tags/v5.1.107.105.tar.gz
    URL_HASH SHA256=48430ffaf43d5454912119b621046230f67fba538e914fdb8d993a9e986a585d)
FetchContent_Declare(talloc
    URL https://www.samba.org/ftp/talloc/talloc-2.6.0.tar.gz
    URL_HASH SHA256=26e4cfaaf37ef924b453079fcc08ef5deb612caf6579b11fe29ebedd6f60d93d)
FetchContent_Declare(libusb
    URL https://github.com/libusb/libusb/releases/download/v1.0.30/libusb-1.0.30.tar.bz2
    URL_HASH SHA256=fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf)
FetchContent_MakeAvailable(proot talloc libusb)

# Android only installs and lets an app run files named lib*.so.
function(add_bundled_program name)
    add_executable(${name} ${ARGN})
    set_target_properties(${name} PROPERTIES
        PREFIX lib SUFFIX .so RUNTIME_OUTPUT_DIRECTORY ${CMAKE_LIBRARY_OUTPUT_DIRECTORY})
endfunction()

add_library(talloc_static STATIC ${talloc_SOURCE_DIR}/talloc.c)
target_include_directories(talloc_static PUBLIC ${talloc_SOURCE_DIR} PRIVATE talloc_config)
target_compile_definitions(talloc_static PRIVATE
    _GNU_SOURCE TALLOC_BUILD_VERSION_MAJOR=2 TALLOC_BUILD_VERSION_MINOR=6 TALLOC_BUILD_VERSION_RELEASE=0)

add_library(usb_static STATIC
    ${libusb_SOURCE_DIR}/libusb/core.c
    ${libusb_SOURCE_DIR}/libusb/descriptor.c
    ${libusb_SOURCE_DIR}/libusb/hotplug.c
    ${libusb_SOURCE_DIR}/libusb/io.c
    ${libusb_SOURCE_DIR}/libusb/strerror.c
    ${libusb_SOURCE_DIR}/libusb/sync.c
    ${libusb_SOURCE_DIR}/libusb/os/events_posix.c
    ${libusb_SOURCE_DIR}/libusb/os/linux_netlink.c
    ${libusb_SOURCE_DIR}/libusb/os/linux_usbfs.c
    ${libusb_SOURCE_DIR}/libusb/os/threads_posix.c)
target_include_directories(usb_static PRIVATE ${libusb_SOURCE_DIR}/android ${libusb_SOURCE_DIR}/libusb)
target_link_libraries(usb_static PUBLIC log)

file(COPY ${libusb_SOURCE_DIR}/libusb/libusb.h DESTINATION ${CMAKE_BINARY_DIR}/include/libusb-1.0)
add_bundled_program(usb_serial_bridge
    ${CMAKE_SOURCE_DIR}/../../../../../../modules/backends/hardware/android/usb_serial_bridge.c)
target_include_directories(usb_serial_bridge PRIVATE ${CMAKE_BINARY_DIR}/include)
target_link_libraries(usb_serial_bridge PRIVATE usb_static)

add_library(program_launcher SHARED program_launcher.c)

include(proot.cmake)
