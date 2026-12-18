# Result protocol

The firmware prints plain ASCII lines ending in CR LF, the same on the SWD link
and on a UART. The host tool parses them (`host/sparkcore/protocol.py`); a
person can read them as they are. The test lines are the ones H7-Prototype's
HwTest printed, unchanged, so its logs and tools keep working; SparkCore adds
the BOARD, value and benchmark lines.

## A run

```
HWTEST START: H7 Prototype hardware test, 3 test(s): h7 ram sd
HWTEST BOARD: board=H7 Prototype; firmware=v1.4.0-3-gabc123; sparkcore=0.1.0; benchmarks=2
WARNING: ...                                  (optional, from the board)

[h7] MCU, 50 MHz to its maximum, internal RAM, CRC/HASH/AES/RNG, temperature
  ok    device ID 0x483 (STM32H72x/73x)
  ..    50.000 MHz: internal RAM, CRC, HASH, AES
  ok    50.000 MHz: 2048 good, 0 bad words
  --    LIMIT: 550 MHz needs CPUFREQ_BOOST, which is not set
  val   die temperature = 34.500 C
[h7] PASS (8123 ms)
...
HWTEST BENCH START: 2 benchmark(s): cpu memory

[bench cpu] SparkMark integer score, per second and per MHz
  bench sparkmark = 1234.567 iter/s
  bench sparkmark-per-mhz = 2.374 iter/s/MHz
[bench cpu] DONE (2105 ms)
...
HWTEST BENCH END

  h7       PASS, passed up to 520.000 MHz
  ram      PASS, passed up to 150.000 MHz
  sd       SKIP
HWTEST RESULT: INCOMPLETE (2 passed, 0 failed, 1 skipped)
Press r to run again.
```

## Lines

| line | meaning |
|---|---|
| `HWTEST START: <board> hardware test, N test(s): a b c` | a new run; everything before it belongs to an older image |
| `HWTEST BOARD: board=..; firmware=..; sparkcore=..; benchmarks=N` | identity of the image (saved with the run) |
| `WARNING: text` | a board-wide warning (e.g. an oscillator that did not start) |
| `[name] what` | a test starts |
| `[name] PASS\|FAIL\|SKIP (n ms)` | a test ends |
| step lines (below) | belong to the running test or benchmark |
| `HWTEST RESUME: test 'x' hung and the watchdog reset the board` | after a stall reset; the run goes on with the next test |
| `HWTEST BENCH START: N benchmark(s): a b` | benchmarks start (only when every test passed) |
| `HWTEST BENCH SKIPPED: test 'x' failed\|was skipped\|did not run; benchmarks run only when every test passed` | the first test that blocked them |
| `[bench name] what` / `[bench name] DONE\|SKIP\|FAIL (n ms)` | a benchmark starts / ends |
| `HWTEST BENCH HUNG: benchmark 'x' hung and the watchdog reset the board` | stall during a benchmark |
| `HWTEST BENCH END` | after the last benchmark |
| `  name RESULT[, passed up to X MHz]` | summary, one per test; the sweep's top passed step |
| `HWTEST RESULT: PASS\|FAIL\|INCOMPLETE (p passed, f failed, s skipped)` | the verdict |
| `Press r to run again.` | the board waits for `r` |
| `name: text` | live values after the result (e.g. `adc: IN1 1.000 V`) |

Step lines start with an eight-character prefix:

| prefix | kind |
|---|---|
| `  ok    ` | a check passed |
| `  FAIL  ` | a check failed (the test fails) |
| `  skip  ` | the test cannot run here (the test is SKIP) |
| `  warn  ` | worth a look, does not fail the test |
| `  ..    ` | doing something that takes time |
| `  --    ` | information; `  --    LIMIT: text` marks a found limit |
| `  val   ` | `name = number unit`, a measured value of a test |
| `  bench ` | `metric = number unit`, a benchmark result |

Numbers are printed as integers with up to three decimals (newlib-nano has no
float printf). Memory tests print `N good, M bad words`; the host adds them
up per test.

## Verdict

- `FAIL` when any test failed or hung below the firmware's own clock.
- `INCOMPLETE` when nothing failed but a test was skipped or did not run.
- `PASS` when every test passed.

A stall above the clock the firmware itself uses is the limit, not a fault:
the runner prints `the firmware can run it slower, so this is its limit and
not a fault` and records the last passed step. Benchmarks never change the
verdict.

## Watchdog and the report block

Before each test the runner writes its index to the report block (kept over a
reset). When the watchdog resets the board during a test, the runner sees the
block, prints `HWTEST RESUME`, marks that test as hung (or as limited, with the
clock it stalled at) and goes on with the next one. The same holds for
benchmarks (their index follows the tests').

## Host to board

One byte at a time: `r` runs again (the board resets itself). Over SWD the
host also writes a heartbeat word; without it the board does not wait for a
reader and drops the oldest text when its ring is full.

## SWD link

A SEGGER-RTT layout control block at the address in `board.json`
(`swd_link_base`): "SEGGER RTT", one up and one down channel (4 KiB and
1 KiB), then a host heartbeat word at offset 24 + 24 * (channels). The host
reads the channel counts from the block, so other layouts (Thermocouple's two
channels each way) are read the same way. The block's first word is written
last, so a host never reads a half-made block; the host never writes RAM
outside a valid block.
