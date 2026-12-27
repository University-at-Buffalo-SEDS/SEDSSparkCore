# Changelog

## Unreleased

- Host tests pass with a temporary folder behind a symlink (macOS's default
  TMPDIR, /var/folders under /private/var): the board shim test compares
  resolved paths, and a test covers it on every host.
- `sparkcore.safety` no longer checks VREFBUF, in sources or images:
  board-specific rules such as the H7 Prototype's VREFBUF ban live in that
  board's repo. The option-byte rule is unchanged and holds for every board.

## 0.2.0

SparkCore carries no board ports any more; each board keeps only its
`board.json`, its test functions and its port, and gets everything else here.

- Removed `boards/h7-prototype` (a copy of H7-Prototype's HwTest) and
  `boards/thermocouple-u535` (a skeleton; the board's real port is
  Thermocouple-prototype/HwTest). The host tests use two host-only fixture
  ports instead (`tests/fixtures/ports`: Cortex-M7 and Cortex-M33, compiled
  against the headers on the host), and check real board repositories named in
  `SPARKCORE_BOARDS` (manifest against sources, simulated run, safety rules).
  The board-specific checks (sweep tables, flash layout, CubeMX clocks) moved
  into the boards' own tests.
- `sparkcore.board.BoardTests`: the hardware test command a board repository's
  `./build.py hwtest` hands over to: the options (`--all`, `--full`, the
  board's selections, one `--<test>` each, `--bench`, `--all-bench`,
  `--no-tui`, `--follow`), the selection, the needs warnings, the host tool
  command line and the exit codes. `port_problems()` checks a port's manifest
  against its C sources.
- board.json `selections`: named test sets, e.g. `all-sdmmc` (`--all` without
  the SD card test); `sparkcore.py run|build --select NAME`.
- `sparkcore.safety`: the VREFBUF and option-byte rules as a check that board
  repositories run over their hardware test sources too.
- No change to the firmware side: runner, protocol, modules and benchmarks are
  as in 0.1.1, so result lines and verdicts are unchanged.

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
