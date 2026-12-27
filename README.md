# SEDS SparkCore

SparkCore is a hardware bring-up test and benchmark framework for SEDS STM32
boards. A board describes its tests in one manifest (`board.json`), writes the
board-specific test functions, and fills in a small port struct. SparkCore
brings everything else:

- the **runner**: runs the selected tests in order, one result each, survives a
  hung test (the watchdog resets the board, the runner marks the test as hung,
  names the clock it stalled at and goes on with the next test), and ends with
  a summary and one verdict: `PASS`, `FAIL` or `INCOMPLETE`;
- the **result protocol**: plain text lines, the same on SWD and UART
  ([docs/protocol.md](docs/protocol.md));
- **sweeps**: every bus is tried from its slowest step to the most the hardware
  supports, and the result says how far it passed;
- reusable **test modules**: memory march and bus-line tests, GPIO shorts,
  transceiver echo, UART loop-back, LED blink and light show
  ([docs/modules.md](docs/modules.md));
- **benchmarks**: CPU (SparkMark), memory read/write/exec per region, crypto
  (hardware against software, signature check), DSP math, interrupt latency,
  DMA, ADC pipeline, storage and frame codec. They run only after every test
  passed ([docs/benchmarks.md](docs/benchmarks.md));
- the **host tool**: live view (TUI), plain monitor, every run saved as text and
  JSON, reopened and compared ([docs/host-tools.md](docs/host-tools.md)).

License: GPLv2 (as SEDS LaunchCore and SEDSnet). Nothing vendored; see
[docs/benchmarks.md](docs/benchmarks.md) for why CoreMark is not included.

## Safety rules

These hold in the code, the docs and the tests ([docs/safety.md](docs/safety.md)):

- Nothing writes option bytes, on any board. The H7 core clock goes to 550 MHz
  only when CPUFREQ_BOOST is already set; SparkCore only reads it.
  `tests/test_safety.py` fails if any source writes them.
- Rules that belong to one board's circuit live in that board's repository,
  not here.
- Every bus is swept slowest to fastest up to the maximum the hardware
  supports (the maximum is in `board.json`; the tables are checked against it).

## Layout

```
core/       runner, reporting, sweeps, SWD link, test modules (C)
bench/      benchmarks and their software reference code (C)
cmake/      sparkcore.cmake: sparkcore_add_hwtest(); fetch example
host/       Python package: manifest, protocol, links, TUI, saved runs, CLI
tools/      sparkcore.py (the host tool); board_hwtest.py.example (a board's tools/hwtest.py)
tests/      host tests (python3 -m unittest discover -s tests); fixtures/ports: two
            host-only fixture ports (Cortex-M7, Cortex-M33)
docs/       porting, protocol, modules, benchmarks, host tools, safety
```

## Using it in a board repository

```cmake
include(cmake/sparkcore_fetch.cmake)      # copy of cmake/sparkcore_fetch.cmake.example, pinned commit
add_executable(MyBoard-HwTest src/port.c src/tests.c startup.s ...)
sparkcore_add_hwtest(MyBoard-HwTest
    MANIFEST ${CMAKE_CURRENT_LIST_DIR}/board.json
    TESTS ${SPARKCORE_TESTS}
    BENCHMARKS ${SPARKCORE_BENCHMARKS})
```

The board writes `main()`: its clock and peripheral set-up, then `spk_run()`
with a `spk_board_t`. See [docs/porting.md](docs/porting.md). SparkCore carries
no board ports: each board keeps its own in its repository (H7-Prototype/HwTest,
Thermocouple-prototype/HwTest), and nothing else:

- `board.json`: tests, buses and their maximum, benchmarks, named selections;
- one `test_<name>_run()` per test;
- the port: `spk_board_t` with its operations, memory regions and benchmark hooks.

The board's `./build.py hwtest` is a thin wrapper: its `tools/hwtest.py` (a copy
of `tools/board_hwtest.py.example`) finds
SparkCore (the pinned commit, cached in `.deps/`, or `--sparkcore DIR`) and
hands `board.json` to `sparkcore.board.BoardTests`, which gives every board the
same options (`--all`, `--full`, the board's selections such as `--all-sdmmc`,
one `--<test>` each, `--bench`, `--all-bench`, `--no-tui`, `--follow`), the same
host tool command line and the same exit codes ([docs/host-tools.md](docs/host-tools.md)).

Run it:

```sh
tools/sparkcore.py run --board ../H7-Prototype/HwTest --all --all-bench   # SWD (default)
tools/sparkcore.py run --board ... --all --uart /dev/ttyACM0            # optional UART
tools/sparkcore.py view runs/<run>.json
tools/sparkcore.py compare runs/<a>.json runs/<b>.json
tools/sparkcore.py sim --board ../Thermocouple-prototype/HwTest          # no board needed
```

## Host tests

```sh
python3 -m unittest discover -s tests
```

They compile the pure C logic and the benchmark reference code for the host
(with sanitizers where available), cross-test the firmware's SWD link against
the host reader, and cover the protocol parser, the TUI (scrolling, mouse,
no jump-back), saved runs and their comparison, the shared board command,
the fixture ports against their manifests, and the safety rules. Python 3.9+
and a host C compiler; no packages to install.

Real board repositories are checked too when named (manifest against sources,
the simulated run, the safety rules over their hardware test sources):

```sh
SPARKCORE_BOARDS=../H7-Prototype:../Thermocouple-prototype python3 -m unittest discover -s tests
```
