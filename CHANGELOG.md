# Changelog

## 0.1.1

- `sparkcore_add_hwtest()` now links the benchmark library into
  CubeMX-generated projects. CubeMX's generated CMake uses the plain form of
  `target_link_libraries()` on the same target, which clashed with the keyword
  form SparkCore used.
- The benchmark harness uses `snprintf`, so the sanitizer test builds on macOS.

## 0.1.0

First version, made from H7-Prototype's HwTest.

- Runner: tests in manifest order, results kept over a watchdog reset (a hung
  test is reported with the clock it stalled at, and the run goes on), summary
  and verdict. Same output lines as H7-Prototype's HwTest, plus the BOARD line,
  measured values (`  val   `) and benchmark lines.
- `sparkcore_add_hwtest()`: test and benchmark tables generated from the
  board's `board.json`, which holds names, descriptions, needs, timeouts, bus
  maxima, benchmarks, OpenOCD target and SWD link address.
- Generic sweep with a check that steps rise to the board's maximum; modules
  for memory march and bus lines, GPIO shorts, transceiver echo, UART
  loop-back and LEDs; SWD text link (SEGGER RTT layout).
- Benchmarks, run only when every test passed: cpu (SparkMark), memory
  (read/write/exec per region), crypto (hardware vs software, signature
  check), math, irq, dma, adc, storage, frame.
- Host tool: live view with per-pane scrolling and mouse wheel, plain monitor,
  saved runs as text and JSON, view and compare, log import, simulation,
  build and flash (never option bytes).
- H7 test image in the first two internal flash sectors (256 KiB), enough for
  all tests and benchmarks; link-time checks that it is whole sectors, fits,
  and that the HyperFlash test sector is past slot B and inside the chip. The
  test image erases the bootloader and LaunchCore metadata copy 0; persist and
  provisioning stay; a FULL `./build.py flash` is needed afterwards.
- Boards: H7 Prototype (reference port, same tests as its HwTest),
  Thermocouple U535 (skeleton port for the Cortex-M33).
- Host tests: native C logic and benchmark reference code, SWD link firmware
  against host, protocol, TUI, saved runs, ports against manifests, safety
  rules (no VREFBUF, no option-byte writes).
