# SparkCore for a board's hardware test firmware (docs/porting.md).
#
#   include(<sparkcore>/cmake/sparkcore.cmake)   # after FetchContent, see README
#
#   sparkcore_add_hwtest(<target>
#       MANIFEST <board.json>
#       TESTS <name>...                 # which tests this image runs, any order
#       [BENCHMARKS <name>...]          # which benchmarks (only those in the manifest)
#       [FIRMWARE_ID <text>]            # default: git describe of the board repository
#       [NO_SWD_LINK])                  # the board brings its own text link
#
#     Adds to <target> (an executable the board created with its own sources,
#     start-up file and linker script):
#       - the SparkCore runner, reporting, sweeps and test modules (core/src)
#       - the selected benchmarks (bench/src), in a static library so nothing
#         that is not selected is linked
#       - a generated table (g_spk_tests[], g_spk_benches[]) in manifest order,
#         with the names and descriptions from the manifest, so they exist once
#       - SPARKCORE_SWD_LINK_BASE, SPARKCORE_FIRMWARE_ID, SPARKCORE_BOARD_NAME,
#         HWTEST_<NAME>=0/1 for every test and SPARKCORE_BENCH_<NAME>=0/1
#       - <binary dir>/sparkcore_image.json: what the image holds, for the host tool
#
#     A test called "led-fun" calls test_led_fun_run() (and test_led_fun_live()
#     when the manifest says "live": true); "run"/"live_run" in the manifest
#     override the names.
include_guard(GLOBAL)
cmake_minimum_required(VERSION 3.20)

get_filename_component(SPARKCORE_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
file(READ "${SPARKCORE_ROOT}/VERSION" SPARKCORE_VERSION)
string(STRIP "${SPARKCORE_VERSION}" SPARKCORE_VERSION)

set(SPARKCORE_CORE_SOURCES
    "${SPARKCORE_ROOT}/core/src/runner.c"
    "${SPARKCORE_ROOT}/core/src/pure.c"
    "${SPARKCORE_ROOT}/core/src/sweep.c"
    "${SPARKCORE_ROOT}/core/src/mem.c"
    "${SPARKCORE_ROOT}/core/src/pins.c"
    "${SPARKCORE_ROOT}/core/src/uart.c"
    "${SPARKCORE_ROOT}/core/src/leds.c")
set(SPARKCORE_SWD_LINK_SOURCE "${SPARKCORE_ROOT}/core/src/swd_link.c")
set(SPARKCORE_INCLUDE_DIRS "${SPARKCORE_ROOT}/core/include" "${SPARKCORE_ROOT}/bench/include")

# Benchmark name -> function and sources (beyond bench_util.c).
set(_SPK_BENCH_cpu spk_bench_cpu sparkmark.c bench_cpu.c)
set(_SPK_BENCH_memory spk_bench_memory bench_memory.c exec_kernel.S)
set(_SPK_BENCH_crypto spk_bench_crypto crypto_sw.c bench_crypto.c)
set(_SPK_BENCH_math spk_bench_math dsp.c bench_math.c)
set(_SPK_BENCH_irq spk_bench_irq bench_irq.c)
set(_SPK_BENCH_dma spk_bench_dma bench_dma.c)
set(_SPK_BENCH_adc spk_bench_adc bench_adc.c)
set(_SPK_BENCH_storage spk_bench_storage bench_storage.c)
set(_SPK_BENCH_frame spk_bench_frame bench_frame.c)
set(SPARKCORE_KNOWN_BENCHMARKS cpu memory crypto math irq dma adc storage frame)

function(_spk_c_string out text)
    string(REPLACE "\\" "\\\\" text "${text}")
    string(REPLACE "\"" "\\\"" text "${text}")
    set(${out} "\"${text}\"" PARENT_SCOPE)
endfunction()

function(_spk_json_or out json default)
    string(JSON value ERROR_VARIABLE err GET "${json}" ${ARGN})
    if(err)
        set(value "${default}")
    endif()
    set(${out} "${value}" PARENT_SCOPE)
endfunction()

function(sparkcore_add_hwtest target)
    cmake_parse_arguments(SPK "NO_SWD_LINK" "MANIFEST;FIRMWARE_ID" "TESTS;BENCHMARKS" ${ARGN})
    if(NOT SPK_MANIFEST)
        message(FATAL_ERROR "sparkcore_add_hwtest(${target}): MANIFEST <board.json> is required")
    endif()
    get_filename_component(SPK_MANIFEST "${SPK_MANIFEST}" ABSOLUTE)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${SPK_MANIFEST}")
    file(READ "${SPK_MANIFEST}" json)
    string(JSON board_name GET "${json}" name)
    _spk_json_or(swd_base "${json}" "" swd_link_base)

    # ---- tests, in manifest order
    string(JSON n LENGTH "${json}" tests)
    math(EXPR last "${n} - 1")
    set(known)
    set(decls)
    set(rows)
    set(defs)
    set(image_tests)
    foreach(i RANGE ${last})
        string(JSON name GET "${json}" tests ${i} name)
        list(APPEND known "${name}")
        string(TOUPPER "${name}" upper)
        string(REPLACE "-" "_" upper "${upper}")
        string(REPLACE "-" "_" cname "${name}")
        if(name IN_LIST SPK_TESTS)
            list(APPEND defs HWTEST_${upper}=1)
            string(JSON what GET "${json}" tests ${i} what)
            _spk_json_or(run "${json}" "test_${cname}_run" tests ${i} run)
            _spk_json_or(live "${json}" "OFF" tests ${i} live)
            _spk_json_or(live_fn "${json}" "test_${cname}_live" tests ${i} live_run)
            string(APPEND decls "void ${run}(void);\n")
            if(live)
                string(APPEND decls "void ${live_fn}(void);\n")
            else()
                set(live_fn NULL)
            endif()
            _spk_c_string(cn "${name}")
            _spk_c_string(cw "${what}")
            string(APPEND rows "    {${cn}, ${cw}, ${run}, ${live_fn}},\n")
            list(APPEND image_tests "\"${name}\"")
        else()
            list(APPEND defs HWTEST_${upper}=0)
        endif()
    endforeach()
    foreach(name IN LISTS SPK_TESTS)
        if(NOT name IN_LIST known)
            message(FATAL_ERROR "Unknown hardware test '${name}'. ${board_name} has: ${known}")
        endif()
    endforeach()
    list(LENGTH image_tests test_count)
    if(test_count EQUAL 0 OR test_count GREATER 16)
        message(FATAL_ERROR "Select 1 to 16 tests (TESTS); ${board_name} has: ${known}")
    endif()

    # ---- benchmarks, in manifest order
    set(bench_known)
    set(bench_rows)
    set(bench_sources "${SPARKCORE_ROOT}/bench/src/bench_util.c")
    set(image_benches)
    _spk_json_or(bn "${json}" 0 benchmarks)
    if(NOT bn STREQUAL "0")
        string(JSON bn LENGTH "${json}" benchmarks)
    endif()
    if(bn GREATER 0)
        math(EXPR blast "${bn} - 1")
        foreach(i RANGE ${blast})
            string(JSON name GET "${json}" benchmarks ${i} name)
            if(NOT name IN_LIST SPARKCORE_KNOWN_BENCHMARKS)
                message(FATAL_ERROR "${SPK_MANIFEST}: unknown benchmark '${name}' (SparkCore has: ${SPARKCORE_KNOWN_BENCHMARKS})")
            endif()
            list(APPEND bench_known "${name}")
            string(TOUPPER "${name}" upper)
            if(name IN_LIST SPK_BENCHMARKS)
                list(APPEND defs SPARKCORE_BENCH_${upper}=1)
                set(spec ${_SPK_BENCH_${name}})
                list(POP_FRONT spec fn)
                foreach(src IN LISTS spec)
                    list(APPEND bench_sources "${SPARKCORE_ROOT}/bench/src/${src}")
                endforeach()
                string(APPEND decls "void ${fn}(void);\n")
                string(JSON what GET "${json}" benchmarks ${i} help)
                _spk_json_or(requires "${json}" "" benchmarks ${i} requires)
                _spk_c_string(cn "${name}")
                _spk_c_string(cw "${what}")
                if(requires STREQUAL "")
                    set(cr NULL)
                else()
                    _spk_c_string(cr "${requires}")
                endif()
                string(APPEND bench_rows "    {${cn}, ${cw}, ${fn}, ${cr}},\n")
                list(APPEND image_benches "\"${name}\"")
            else()
                list(APPEND defs SPARKCORE_BENCH_${upper}=0)
            endif()
        endforeach()
    endif()
    foreach(name IN LISTS SPK_BENCHMARKS)
        if(NOT name IN_LIST bench_known)
            message(FATAL_ERROR "Benchmark '${name}' is not enabled for ${board_name} (its manifest has: ${bench_known})")
        endif()
    endforeach()
    list(LENGTH image_benches bench_count)
    if(bench_count GREATER 16)
        message(FATAL_ERROR "At most 16 benchmarks")
    endif()
    if(bench_count EQUAL 0)
        set(bench_table "const spk_bench_t g_spk_benches[1] = {{NULL, NULL, NULL, NULL}};\n")
    else()
        set(bench_table "const spk_bench_t g_spk_benches[] = {\n${bench_rows}};\n")
    endif()

    # ---- the generated table
    set(gen "${CMAKE_CURRENT_BINARY_DIR}/sparkcore_${target}")
    file(MAKE_DIRECTORY "${gen}")
    file(CONFIGURE OUTPUT "${gen}/sparkcore_table.c" CONTENT
"/* Generated by sparkcore_add_hwtest() from ${SPK_MANIFEST}. Do not edit. */
#include \"sparkcore/port.h\"

${decls}
const spk_test_t g_spk_tests[] = {
${rows}};
const unsigned g_spk_test_count = ${test_count};
${bench_table}const unsigned g_spk_bench_count = ${bench_count};
" @ONLY)
    list(JOIN image_tests ", " tests_json)
    list(JOIN image_benches ", " benches_json)

    if(SPK_FIRMWARE_ID)
        set(firmware "${SPK_FIRMWARE_ID}")
    else()
        find_package(Git QUIET)
        set(firmware "unknown")
        if(GIT_FOUND)
            execute_process(COMMAND "${GIT_EXECUTABLE}" describe --always --dirty --tags
                            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" OUTPUT_VARIABLE firmware
                            OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
            if(NOT firmware)
                set(firmware "unknown")
            endif()
        endif()
    endif()
    file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/sparkcore_image.json" CONTENT
"{\"manifest\": \"${SPK_MANIFEST}\", \"board\": \"${board_name}\", \"firmware\": \"${firmware}\", \"sparkcore\": \"${SPARKCORE_VERSION}\", \"tests\": [${tests_json}], \"benchmarks\": [${benches_json}]}
" @ONLY)

    set(core ${SPARKCORE_CORE_SOURCES})
    if(NOT SPK_NO_SWD_LINK)
        if(swd_base STREQUAL "")
            message(FATAL_ERROR "${SPK_MANIFEST}: swd_link_base is needed for the SWD report link (or NO_SWD_LINK)")
        endif()
        list(APPEND core "${SPARKCORE_SWD_LINK_SOURCE}")
    endif()
    target_sources(${target} PRIVATE ${core} "${gen}/sparkcore_table.c")
    list(REMOVE_DUPLICATES bench_sources)
    if(bench_count GREATER 0)
        add_library(${target}_sparkcore_bench STATIC ${bench_sources})
        target_include_directories(${target}_sparkcore_bench PRIVATE ${SPARKCORE_INCLUDE_DIRS})
        # Not target_link_libraries(): CMake refuses its plain and keyword forms
        # on one target, and STM32CubeMX's generated CMakeLists.txt links the
        # board's target with the plain form while other boards use PRIVATE.
        set_property(TARGET ${target} APPEND PROPERTY LINK_LIBRARIES ${target}_sparkcore_bench m)
        set(bench_lib ${target}_sparkcore_bench)
    endif()
    target_include_directories(${target} PRIVATE ${SPARKCORE_INCLUDE_DIRS})
    _spk_c_string(cboard "${board_name}")
    _spk_c_string(cfirm "${firmware}")
    set(common SPARKCORE_BOARD_NAME=${cboard} SPARKCORE_FIRMWARE_ID=${cfirm})
    if(NOT swd_base STREQUAL "")
        list(APPEND common SPARKCORE_SWD_LINK_BASE=${swd_base}u)
    endif()
    target_compile_definitions(${target} PRIVATE ${defs} ${common})
    if(bench_lib)
        target_compile_definitions(${bench_lib} PRIVATE ${common})
    endif()
endfunction()
