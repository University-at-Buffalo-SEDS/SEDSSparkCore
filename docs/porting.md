# Porting a board

A board keeps everything that is about its hardware: pins, clocks, buses and
their limits, wiring, which tests and benchmarks it has, and what the tests
are called and do. SparkCore keeps everything that is the same on every
board. The line between them is three things:

1. `board.json`, the manifest;
2. the test functions, one per test in the manifest;
3. `spk_board_t`: the port operations, the memory regions and the benchmark
   hooks, passed to `spk_run()` from the board's `main()`.

SparkCore carries no board ports. The two ports are in their boards'
repositories: H7-Prototype/HwTest (STM32H735, Cortex-M7: every module and
benchmark) and Thermocouple-prototype/HwTest (STM32U535, Cortex-M33). The host
tests use two small fixture ports instead (tests/fixtures/ports), and check
real repositories when they are named in `SPARKCORE_BOARDS`.

## board.json

```json
{
  "schema": 1,
  "name": "H7 Prototype",                  // printed in HWTEST START, run files
  "project": "H7-HwTest",
  "mcu": "STM32H735IGK6",
  "device_id": "0x483",                    // DBGMCU IDCODE, for the flash tool
  "flash_address": "0x08000000",           // where the test image goes
  "flash_note": "...", "power_note": "...", "silence_help": "...",
  "openocd": {"interface": "interface/stlink.cfg", "target": "target/stm32h7x.cfg", "cpu": "stm32h7x.cpu0"},
  "swd_link_base": "0x2001E000",           // the SWD link control block (8 KiB reserved)
  "uart_baud": 115200,
  "tests": [
    {"name": "h7", "what": "short description, printed by the firmware",
     "help": "longer text for the host tool", "timeout_s": 30,
     "needs": "external wiring; such tests are not part of --all",
     "live": true,                         // test_<name>_live() runs after the result
     "only_by_name": true,                 // not part of --all/--full
     "optional_hardware": "an SD card"}    // skipped without it
  ],
  "buses": [
    {"test": "sd", "what": "SDMMC1", "unit": "kHz", "max": 50000, "note": "..."}
  ],
  "selections": [                          // named test sets: --all-sdmmc in ./build.py hwtest,
    {"name": "all-sdmmc", "aliases": ["all-no-sd"],   // --select all-sdmmc in sparkcore.py
     "base": "all", "exclude": ["sd"], "help": "as --all without the SD card"}
  ],
  "benchmarks": [
    {"name": "storage", "help": "...", "requires": "sd", "timeout_s": 20}
  ]
}
```

- Up to 16 tests and 16 benchmarks; names are `[a-z0-9-]`. A test `led-fun`
  calls `void test_led_fun_run(void)`.
- `buses` lists every swept bus with the most its hardware supports. The
  board's sweep tables must rise to exactly that value; each board's own
  tests check that (H7-Prototype `tests/test_hwtest.py`, Thermocouple-prototype
  `tests/test_project.py`).
- `selections` name test sets for the host tools: `base` is `all` (every
  test that needs no wiring) or `full`, `exclude` leaves tests out. Names may
  not repeat a test, `all` or `full`.
- `requires` on a benchmark names tests that set the hardware up; the
  benchmark is skipped (with the reason) unless they passed since this boot
  (not before a watchdog reset).

## What the board repository holds

```
HwTest/board.json             the manifest
HwTest/src/*.c                test_<name>_run() per test, the port (spk_board_t), benchmark hooks
HwTest/CMakeLists.txt         the image: CubeMX sources + sparkcore_add_hwtest()
cmake/sparkcore_fetch.cmake   copy of cmake/sparkcore_fetch.cmake.example (SPARKCORE_REF: pinned commit)
tools/hwtest.py               copy of tools/board_hwtest.py.example: finds SparkCore, nothing else
```

Its `./build.py hwtest` takes the options from `sparkcore.board.BoardTests`
([host-tools.md](host-tools.md#in-a-board-repository)), builds the image,
programs it (its own chip and power checks first) and runs SparkCore's host
tool. Its tests check what is about its hardware (sweep tables against
board.json, flash layout, clocks against CubeMX) and can call
`sparkcore.board.port_problems()` and `sparkcore.safety.scan()`.

## CMake

```cmake
include(<sparkcore>/cmake/sparkcore.cmake)          # or the fetch example
sparkcore_add_hwtest(<target>
    MANIFEST board.json
    TESTS h7 ram flash
    BENCHMARKS cpu memory
    [FIRMWARE_ID text]                              # default: git describe
    [NO_SWD_LINK])
```

It generates the test table from the manifest (names and descriptions exist
only there), adds the runner, the modules and the selected benchmarks, and
defines `HWTEST_<NAME>=0/1`, `SPARKCORE_BENCH_<NAME>=0/1`,
`SPARKCORE_BOARD_NAME`, `SPARKCORE_FIRMWARE_ID` and `SPARKCORE_SWD_LINK_BASE`.
It also writes `sparkcore_image.json` next to the build with what the image
holds.

## The port API (`core/include/sparkcore/port.h`)

### spk_port_ops_t

| operation | required | what |
|---|---|---|
| `write(text, len)` | yes | text to the host: the SWD link (default) and/or a UART. Must not block for ever. |
| `fault_write` | no | the same from a fault handler: no interrupts, no tick |
| `read_key()` | no | one byte from the host or -1 (`r` runs again) |
| `millis()` | yes | millisecond tick |
| `cycles()` | yes | free-running cycle counter (DWT->CYCCNT) |
| `cpu_hz()` | yes | the core clock now |
| `alive(now)` | yes | a test makes progress: the board may feed its watchdog |
| `reset_by_watchdog()` | no | the last reset was a stall reset |
| `link_init(keep)` | no | set up the text link; keep text of the run before a reset |
| `watchdog_start()` | no | start the stall watchdog (H7: IWDG1, about 14 s) |
| `start()` | no | after the watchdog: LED engine and the like |
| `status(s)` | no | running / pass / fail / incomplete, e.g. LED colour |
| `report_flush(p, n)` | no | the report block changed (clean it from a D-cache) |
| `before_tests(resumed)` | no | board warnings printed before the first test |
| `after_tests(verdict)` | no | after the summary (H7: led-fun's colours) |
| `idle()` | no | polled in the final loop (live values) |
| `system_reset()` | no | on `r`: close the link, reset |
| `caches(on)` | no | memory benchmark: caches on/off |

### spk_mem_region_t (memory benchmark)

`{name, base, size, flags, requires, prepare, finish, place_code}`.
`flags`: `SPK_MEM_READ`, `SPK_MEM_WRITE`, `SPK_MEM_EXEC`. `requires` names a
test that must have passed since this boot (it sets the memory up; after a
watchdog reset that set-up is gone and the region is skipped). `prepare()` maps or
clocks the memory (and may fill in `base`/`size` at run time, e.g. the free
part of SRAM); `finish()` undoes it. `place_code(code, len)` puts the exec
kernel into a memory that cannot simply be written (flash) and returns where
it is; without it, writable regions get a copy and read-only regions run the
kernel in place only if it already is there.

### spk_bench_port_t (use-case benchmarks)

Hardware units (`sha256_hw`, `aes128_hw`, `crc32_hw`), the bootloader's
signature check (`sig_verify`, `sig_name`), a frame codec (`frame_encode`,
`frame_decode`, `frame_name`), a block device (`block_read`, `block_write`,
`block_scratch`) and a file write (`file_write`), an ADC capture
(`adc_capture`, `adc_max_rate_hz`), a DMA copy (`dma_copy` with its buffers),
and a free interrupt line (`irq_number`, `irq_priority_bits`). A NULL hook
skips that measurement and the output says why.

### spk_report_t

A small block in RAM that survives a reset (`.noinit`, or a fixed address):
which test or benchmark runs, the results so far and the sweep position. The
runner owns it; the board only places it.

## The two ports, side by side

| | H7 Prototype (H7-Prototype/HwTest) | Thermocouple Prototype (Thermocouple-prototype/HwTest) |
|---|---|---|
| core | Cortex-M7, 520 MHz (550 if CPUFREQ_BOOST is set) | Cortex-M33, 48 MHz (8 MHz crystal, PLL) |
| `write` | SWD link + USART2 (ST-Link V3 VCP) | SWD link |
| SWD link base | 0x2001E000 (top 8 KiB of DTCM) | 0x20000400 (`BOARD_RAM_SWD_LINK`) |
| report block | `.noinit` in AXI SRAM | 0x20000200 (`BOARD_RAM_HWTEST`), own linker region |
| `millis` / `cycles` | HAL tick / DWT | HAL tick / DWT |
| watchdog | IWDG1, fed from the LED timer while `alive` is recent | IWDG (4 s), fed while tests make progress |
| `reset_by_watchdog` | RCC RSR IWDG1RSTF | RCC CSR IWDGRSTF (or a saved crash record) |
| `caches` | I- and D-cache | ICACHE |
| `status`, `start` | 9 LEDs, software PWM | none (no LEDs) |
| memory regions | ITCM, DTCM, AXI SRAM (free part), SRAM1/2, internal flash, HyperRAM, HyperFlash XIP | SRAM1/2 (free part), SRAM4, internal flash |
| crypto hooks | HASH, CRYP, CRC, LaunchCore Ed25519 | HASH, CRC |
| DMA, ADC, storage | DMA1 mem2mem, TIM6/ADC1/DMA, SD card | GPDMA mem2mem, ADC1 (VREFINT) by GPDMA; storage not applicable (no SD) |
| frame codec | none in the test image (skips) | the board's link framing (CRC-32 frames, as on USB/SWD) |
| bench IRQ line | SAI4 (unused) | FMAC (unused) |
| tests | h7 rtc ram flash adc dac sd can header leds led-fun usb uart loop | mcu lse adc supply input cj can gpio usb |
| test image | first two internal flash sectors (256 KiB); overwrites the bootloader | first 128 KiB of flash; overwrites the first stage and the start of slot A |

## Hard rules for ports

- Never use or enable VREFBUF. Boards with an external reference (H7: REF3430)
  measure it; boards without one use VDDA.
- Never write option bytes, also not "temporarily". Read them if a test
  depends on them.
- Sweep every bus from its slowest step to the most the hardware supports, and
  put that maximum in `board.json`.
- A test that changes a clock puts it back before it returns, also on failure.

## The test image in flash

The test image is temporary: it may overwrite the bootloader and whatever
follows it in internal flash, and the board needs a full reflash after
testing. On the H7 the 256 KiB image erases the bootloader (sector 0) and
LaunchCore metadata copy 0 (sector 1, 0x08020000); persist (0x08060000) and
the provisioning record (0x080C0000) stay, and the board needs a FULL
`./build.py flash` (not `--stage bootloader` or `--stage app`). Give it as much internal flash as it needs, in whole
sectors, and keep the sectors the tests themselves write (the H7's HyperFlash
test sector) outside it. The H7 linker script shows how: its flash region is
two 128 KiB sectors, and `ASSERT`s stop the link when the image does not fit,
the region is not whole sectors, or the HyperFlash scratch sector is not past
firmware slot B and inside the chip.

## Toolchain flags

The benchmark library is a separate static library. It gets the CPU and float
ABI flags (`-mcpu`, `-mfpu`, `-mfloat-abi`) only from the global
`CMAKE_C_FLAGS`, so put them there in the toolchain file (as the STM32CubeMX
toolchain files do), not only on the board's executable target.
