cmake_minimum_required(VERSION 3.22)

# H7 Prototype hardware test firmware on SparkCore: the reference board port
# (README.md). It is what H7-Prototype/HwTest/ will hold once the board moves
# onto SparkCore; here it builds against an H7-Prototype checkout for the
# board's generated CubeMX code, HAL, start-up file and toolchain file.
#
#   cmake -S boards/h7-prototype -B build/h7 -G Ninja \
#         -DH7_ROOT=/path/to/H7-Prototype \
#         -DCMAKE_TOOLCHAIN_FILE=/path/to/H7-Prototype/cmake/gcc-arm-none-eabi.cmake \
#         "-DSPARKCORE_TESTS=h7;ram;flash" "-DSPARKCORE_BENCHMARKS=cpu;memory"
#
# The image takes the first two internal flash sectors (hwtest.ld): it erases
# the bootloader and LaunchCore metadata copy 0 (0x08020000); persist
# (0x08060000) and provisioning (0x080C0000) stay. Afterwards a FULL
# ./build.py flash in H7-Prototype (not --stage bootloader or --stage app).
#
# Inside H7-Prototype (after the move) H7_ROOT is the repository and SparkCore
# comes from FetchContent at a pinned tag (cmake/sparkcore_fetch.cmake.example).

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS TRUE)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_PROJECT_NAME H7-HwTest)
project(${CMAKE_PROJECT_NAME} C ASM)

set(H7_ROOT "" CACHE PATH "H7-Prototype checkout (Core/, Drivers/, Bootloader/, cmake/)")
if(NOT H7_ROOT)
    get_filename_component(_up "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
    if(EXISTS "${_up}/Core/Src/main.c" AND EXISTS "${_up}/H7-Prototype.ioc")
        set(H7_ROOT "${_up}")
    else()
        message(FATAL_ERROR "Set H7_ROOT to an H7-Prototype checkout")
    endif()
endif()
set(SPARKCORE_DIR "" CACHE PATH "SparkCore checkout (default: the repository this port is in)")
if(NOT SPARKCORE_DIR)
    get_filename_component(SPARKCORE_DIR "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
endif()
include("${SPARKCORE_DIR}/cmake/sparkcore.cmake")

set(SPARKCORE_TESTS "" CACHE STRING "Tests to build in (board.json)")
set(SPARKCORE_BENCHMARKS "" CACHE STRING "Benchmarks to build in (board.json); run only when every test passed")

# LaunchCore: the HyperBus and clock drivers of the bootloader, and its
# Ed25519 check for the crypto benchmark.
include("${H7_ROOT}/cmake/launchcore_fetch.cmake")

set(_core gpio dma adc dac tim crc cryp hash rng rtc dts fdcan sdmmc octospi usart usb_otg
    stm32h7xx_hal_msp system_stm32h7xx syscalls sysmem)
list(TRANSFORM _core PREPEND "${H7_ROOT}/Core/Src/")
list(TRANSFORM _core APPEND ".c")
file(GLOB _hal "${H7_ROOT}/Drivers/STM32H7xx_HAL_Driver/Src/*.c")
set(_lc_drivers
    "${LC}/bootloader/drivers/hyperbus/hyperbus_flash.c"
    "${LC}/bootloader/drivers/hyperbus/hyperbus_ram.c"
    "${LC}/bootloader/drivers/stm32h7/hyperbus_stm32h7.c"
    "${LC}/bootloader/drivers/stm32h7/stm32h7_clock.c")
add_library(h7_hal OBJECT ${_hal} ${_core} ${_lc_drivers})
add_executable(${CMAKE_PROJECT_NAME}
    src/port.c src/leds.c src/test_h7.c src/test_memory.c src/test_analog.c src/test_io.c src/bench_port.c
    "${H7_ROOT}/Bootloader/memory_bus.c" "${H7_ROOT}/startup_stm32h735xx.s")
target_link_libraries(${CMAKE_PROJECT_NAME} PRIVATE h7_hal)
sparkcore_add_hwtest(${CMAKE_PROJECT_NAME}
    MANIFEST "${CMAKE_CURRENT_LIST_DIR}/board.json"
    TESTS ${SPARKCORE_TESTS}
    BENCHMARKS ${SPARKCORE_BENCHMARKS})

set(_inc
    "${CMAKE_CURRENT_LIST_DIR}/src"
    "${H7_ROOT}/Core/Inc"
    "${H7_ROOT}/Bootloader"
    "${LC}/bootloader/include"
    "${H7_ROOT}/Drivers/STM32H7xx_HAL_Driver/Inc"
    "${H7_ROOT}/Drivers/STM32H7xx_HAL_Driver/Inc/Legacy"
    "${H7_ROOT}/Drivers/CMSIS/Device/ST/STM32H7xx/Include"
    "${H7_ROOT}/Drivers/CMSIS/Include")
set(_defs USE_HAL_DRIVER STM32H735xx USE_PWR_DIRECT_SMPS_SUPPLY)
foreach(_t IN ITEMS h7_hal ${CMAKE_PROJECT_NAME})
    target_include_directories(${_t} PRIVATE ${_inc})
    target_compile_definitions(${_t} PRIVATE ${_defs})
    target_compile_options(${_t} PRIVATE $<$<COMPILE_LANGUAGE:C>:-O2>)
endforeach()
if(TARGET ${CMAKE_PROJECT_NAME}_sparkcore_bench)
    target_compile_options(${CMAKE_PROJECT_NAME}_sparkcore_bench PRIVATE
        $<$<COMPILE_LANGUAGE:C>:-O2 -Wextra -Werror>)
endif()
if("crypto" IN_LIST SPARKCORE_BENCHMARKS)
    # Only the backend of LaunchCore's Ed25519 check (no key table needed).
    add_library(h7_ed25519 OBJECT
        "${LC}/bootloader/src/ed25519_monocypher.c"
        "${LC}/third_party/monocypher/monocypher.c"
        "${LC}/third_party/monocypher/monocypher-ed25519.c")
    target_include_directories(h7_ed25519 PRIVATE "${LC}/bootloader/include" "${LC}/third_party/monocypher")
    target_compile_definitions(h7_ed25519 PRIVATE LAUNCHCORE_SIGNING=1)
    target_compile_options(h7_ed25519 PRIVATE -O2)
    target_link_libraries(${CMAKE_PROJECT_NAME} PRIVATE h7_ed25519)
    target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE LAUNCHCORE_SIGNING=1)
endif()
# The h7 test and the memory benchmark read and write ITCM, which starts at address 0.
target_compile_options(${CMAKE_PROJECT_NAME} PRIVATE
    $<$<COMPILE_LANGUAGE:C>:-Wextra -Werror -fno-delete-null-pointer-checks>)
if(TARGET ${CMAKE_PROJECT_NAME}_sparkcore_bench)
    target_compile_options(${CMAKE_PROJECT_NAME}_sparkcore_bench PRIVATE
        $<$<COMPILE_LANGUAGE:C>:-fno-delete-null-pointer-checks>)
endif()
target_link_options(${CMAKE_PROJECT_NAME} PRIVATE -T "${CMAKE_CURRENT_LIST_DIR}/hwtest.ld")
set_property(TARGET ${CMAKE_PROJECT_NAME} APPEND PROPERTY LINK_DEPENDS "${CMAKE_CURRENT_LIST_DIR}/hwtest.ld")
add_custom_command(TARGET ${CMAKE_PROJECT_NAME} POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${CMAKE_PROJECT_NAME}> "${CMAKE_BINARY_DIR}/${CMAKE_PROJECT_NAME}.bin"
    VERBATIM)
