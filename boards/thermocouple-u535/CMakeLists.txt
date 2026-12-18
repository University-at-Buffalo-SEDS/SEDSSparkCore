cmake_minimum_required(VERSION 3.22)

# SparkCore skeleton port for the Thermocouple U535 (README.md): checks that the
# port API fits a Cortex-M33 board. CMSIS registers only, no HAL; it builds
# against a Thermocouple-prototype checkout for the CMSIS headers, start-up
# file, system file and toolchain file.
#
#   cmake -S boards/thermocouple-u535 -B build/tc -G Ninja \
#         -DTC_ROOT=/path/to/Thermocouple-prototype \
#         -DCMAKE_TOOLCHAIN_FILE=/path/to/Thermocouple-prototype/cmake/gcc-arm-none-eabi.cmake \
#         "-DSPARKCORE_TESTS=mcu;can" "-DSPARKCORE_BENCHMARKS=cpu;memory;crypto;math;irq"

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_PROJECT_NAME TC-SparkCore)
project(${CMAKE_PROJECT_NAME} C ASM)
# The board's toolchain file links with its CubeMX script; this image brings its own.
string(REGEX REPLACE "-T *\"[^\"]*STM32U535xx_[A-Z]+\\.ld\"" "" CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS}")

set(TC_ROOT "" CACHE PATH "Thermocouple-prototype checkout (Drivers/, Core/, cmake/)")
if(NOT TC_ROOT)
    message(FATAL_ERROR "Set TC_ROOT to a Thermocouple-prototype checkout")
endif()
set(SPARKCORE_DIR "" CACHE PATH "SparkCore checkout (default: the repository this port is in)")
if(NOT SPARKCORE_DIR)
    get_filename_component(SPARKCORE_DIR "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
endif()
include("${SPARKCORE_DIR}/cmake/sparkcore.cmake")
set(SPARKCORE_TESTS "mcu;can" CACHE STRING "Tests to build in (board.json)")
set(SPARKCORE_BENCHMARKS "cpu;memory;crypto;math;irq" CACHE STRING "Benchmarks to build in (board.json)")

add_executable(${CMAKE_PROJECT_NAME} src/port.c src/tests.c
    "${TC_ROOT}/Core/Src/system_stm32u5xx.c" "${TC_ROOT}/Core/Src/syscalls.c" "${TC_ROOT}/Core/Src/sysmem.c"
    "${TC_ROOT}/startup_stm32u535xx.s")
sparkcore_add_hwtest(${CMAKE_PROJECT_NAME}
    MANIFEST "${CMAKE_CURRENT_LIST_DIR}/board.json"
    TESTS ${SPARKCORE_TESTS}
    BENCHMARKS ${SPARKCORE_BENCHMARKS})
target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}/src"
    "${TC_ROOT}/Drivers/CMSIS/Device/ST/STM32U5xx/Include"
    "${TC_ROOT}/Drivers/CMSIS/Include")
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE STM32U535xx)
target_compile_options(${CMAKE_PROJECT_NAME} PRIVATE $<$<COMPILE_LANGUAGE:C>:-O2 -Wextra -Werror>)
if(TARGET ${CMAKE_PROJECT_NAME}_sparkcore_bench)
    target_compile_options(${CMAKE_PROJECT_NAME}_sparkcore_bench PRIVATE $<$<COMPILE_LANGUAGE:C>:-O2 -Wextra -Werror>)
endif()
target_link_options(${CMAKE_PROJECT_NAME} PRIVATE -T "${CMAKE_CURRENT_LIST_DIR}/hwtest.ld")
set_property(TARGET ${CMAKE_PROJECT_NAME} APPEND PROPERTY LINK_DEPENDS "${CMAKE_CURRENT_LIST_DIR}/hwtest.ld")
add_custom_command(TARGET ${CMAKE_PROJECT_NAME} POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${CMAKE_PROJECT_NAME}> "${CMAKE_BINARY_DIR}/${CMAKE_PROJECT_NAME}.bin"
    VERBATIM)
