# Host tools

`tools/sparkcore.py` (package `host/sparkcore`): Python 3.9+, standard library
only. pyserial is needed only for `--uart`; OpenOCD for the SWD link.

## Commands

```sh
tools/sparkcore.py run     --board ../H7-Prototype/HwTest --all [--select all-sdmmc] [--bench cpu memory | --all-bench]
tools/sparkcore.py run     --board ... h7 ram flash --uart /dev/ttyACM0
tools/sparkcore.py view    runs/<run>.json            # live view of a saved run (--text: print it)
tools/sparkcore.py compare runs/<a>.json runs/<b>.json
tools/sparkcore.py parse   --board ... capture.log    # save a captured log as a run
tools/sparkcore.py sim     --board ... [--fail ram] [--hang flash] [--no-bench] [--speed 4]
tools/sparkcore.py build   --board ... -B build/hwtest --all --all-bench -- -DCMAKE_TOOLCHAIN_FILE=...
tools/sparkcore.py flash   --board ... build/hwtest/H7-HwTest.bin [--connect "port=SWD sn=..."]
```

- `--board` is the folder with the board's board.json, in the board's own
  repository (usually `HwTest/`).
- Test selection: names, `--all` (every test that needs no wiring), `--full`
  (every test), `--select NAME` (a board.json selection, e.g. `all-sdmmc`;
  repeatable), `--without`; tests marked `only_by_name` come only when named.
  The image on the board must have been built with the same tests.
- Exit codes: 0 PASS, 1 FAIL, 3 INCOMPLETE, 4 no verdict, 2 usage.
- `flash` writes the image at the manifest's `flash_address` with
  STM32_Programmer_CLI and verifies it; it refuses option-byte,
  read-protection and erase (`-e`, e.g. `-e all`) arguments (docs/safety.md).
  The test image overwrites the bootloader and what follows it; on the H7
  that is the bootloader and LaunchCore metadata copy 0 (0x08020000), while
  persist (0x08060000) and provisioning (0x080C0000) stay. Afterwards a FULL
  H7-Prototype `./build.py flash` is needed, not `--stage bootloader` or
  `--stage app` (docs/hardware-tests.md).

## Links

Reporting goes over **SWD by default**: an ST-Link V2 has no UART. The host
starts OpenOCD with the manifest's interface and target, finds the control
block at `swd_link_base` and reads the text ring while the CPU runs
(`host/sparkcore/link.py`). It also resets the board through the same probe.
`--uart DEV` uses a serial port instead (the board must print there too, as
the H7 does on USART2); then the board is reset by hand.

## Live view

Three panes, each scrolling on its own:

| pane | shows |
|---|---|
| list (left) | done, running and coming tests, then the benchmarks (or why they were skipped) |
| details (right, top) | every step of the shown test or benchmark, with times, memory read counts, limits and values |
| output (right, bottom) | what the board sent, raw |

| key | |
|---|---|
| Tab / Shift-Tab | next / previous pane |
| Up, Down (k, j) | list: choose a test; other panes: scroll a line |
| PgUp, PgDn (b, space) | scroll a page |
| Home, End (g, G) | top / bottom; End follows new lines again |
| mouse wheel | scrolls the pane under the pointer; a click focuses a pane |
| f | follow the running test, all panes back to the end |
| o | output pane full height |
| r | run again (after the result, or when the board is stuck) |
| q | quit |

A pane that was scrolled up stays on the same lines while new ones stream in;
it follows again at the bottom (End, PgDn or the wheel down to the end). The
top lines show the board, the firmware version, the link, the progress and the
verdict; the bottom the board's warning and live values.

## Saved runs

Every `run` (and `sim --save`, `parse`) writes two files to `runs/` (`--runs`):

- `<board>-<date>-<firmware>.txt`: readable: board, firmware (git describe of
  the board repository at build time), SparkCore version, date, every test with
  its result, sweep limit and the bus maximum from the manifest, every check,
  warning, limit and measured value, the benchmarks and their numbers (or why
  they were skipped), then everything the board sent.
- `<board>-<date>-<firmware>.json`: the same as data (`format: 1`), including
  the raw lines with their times.

`view` reopens a run by parsing its raw lines again, so a saved run looks just
like the live one. `compare A B` lists per test the result and sweep limit of
both runs (marking changes), new and gone warnings, changed values, and every
benchmark number with its change in percent.

## Simulation

`sim` plays a scripted run of any manifest through the live view or the plain
monitor, with a failing or hanging test on request. The host tests use the
same script for the fixture ports and for every board named in
`SPARKCORE_BOARDS`.

## In a board repository

A board's `./build.py hwtest` uses `sparkcore.board.BoardTests`
(`host/sparkcore/board.py`), so the hardware test command is the same on every
board. The board's `tools/hwtest.py` only finds SparkCore (`--sparkcore DIR`,
`$SPARKCORE_DIR`, or the commit pinned in `cmake/sparkcore_fetch.cmake`,
cached in `.deps/sparkcore-<commit>` and fetched there on first use) and hands
over its `board.json`. An override (`--sparkcore`, `$SPARKCORE_DIR`) is printed
on stderr with whether it is the pinned commit. The cache is used, by the shim
and by the CMake build, only when its HEAD is exactly the pinned commit;
otherwise both stop and say to delete it.

```python
board = BoardTests(REPO_ROOT / "HwTest", sparkcore_dir)
board.add_arguments(parser)            # --all, --full, selections, --<test>, --bench, --all-bench, --no-tui, --follow
names, benches = board.chosen(args)    # manifest order; ValueError for unknown names
board.needs(names)                     # "usb: a USB data cable ..." for the wiring a test needs
cmd = board.run_command(names, benches, runs, uart=..., connect=..., plain=..., follow=...)
board.verdict(code)                    # PASS, FAIL, INCOMPLETE; None for no verdict (4)
board.port_problems()                  # manifest against the C sources, for the board's tests
```

The board keeps building the image (its CMake calls `sparkcore_add_hwtest()`),
programming it and the checks it makes first (chip ID, power). Its tests can
use `sparkcore.board.port_problems()` and `sparkcore.safety.scan()` on its
`HwTest/` folder.
