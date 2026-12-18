"""Sample logs in the firmware's format, for the host tests."""

H7_RUN = """\
garbage of the previous image
HWTEST RESULT: PASS (1 passed, 0 failed, 0 skipped)


HWTEST START: H7 Prototype hardware test, 4 test(s): h7 ram led-fun sd
HWTEST BOARD: board=H7 Prototype; firmware=v1.2.3-4-gabc; sparkcore=0.1.0; benchmarks=2
WARNING: the 25 MHz oscillator did not start
  --    this line belongs to no test

[h7] MCU, 50 MHz to its maximum, internal RAM, CRC/HASH/AES/RNG, temperature
  ok    device ID 0x483
  ..    sweeping the core clock
  ok    50.000 MHz: 1000 good, 0 bad words
  --    LIMIT: 550 MHz needs CPUFREQ_BOOST, which is not set; the sweep stops at 520 MHz
  val   temperature = 31.250 C
[h7] PASS (1234 ms)

[ram] HyperRAM, 13 to 166 MHz (rated 100), all 64 MiB
  ..    166.250 MHz: write and read 1 MiB

HWTEST RESUME: test 'ram' hung and the watchdog reset the board
  --    the firmware can run it slower, so this is its limit and not a fault; the steps after it were not run

[led-fun] light show
  ok    show done
[led-fun] PASS (30000 ms)

[sd] micro-SD card, 5 to 50 MHz
  skip  card detect (PG2) is high: no card in J7
[sd] SKIP (3 ms)

HWTEST BENCH SKIPPED: test 'sd' was skipped; benchmarks run only when every test passed

  h7       PASS, passed up to 520.000 MHz
  ram      PASS, passed up to 150.000 MHz
  led-fun  PASS
  sd       SKIP
HWTEST RESULT: INCOMPLETE (3 passed, 0 failed, 1 skipped)
Press r to run again.
adc: IN1 1.000 V
"""

BENCH_RUN = """\
HWTEST START: Thermocouple U535 hardware test, 1 test(s): mcu
HWTEST BOARD: board=Thermocouple U535; firmware=abc; sparkcore=0.1.0; benchmarks=2
[mcu] MCU ID
  ok    device ID 0x455
[mcu] PASS (5 ms)

HWTEST BENCH START: 2 benchmark(s): cpu memory

[bench cpu] SparkMark integer score
  bench sparkmark = 1234.500 iter/s
  bench sparkmark per MHz = 12.345 iter/s/MHz
[bench cpu] DONE (2000 ms)

[bench memory] read/write/exec speed
  bench SRAM read = 300.000 MB/s
  ..    HyperFlash exec
HWTEST BENCH HUNG: benchmark 'memory' hung and the watchdog reset the board
HWTEST BENCH END

  mcu      PASS
HWTEST RESULT: PASS (1 passed, 0 failed, 0 skipped)
"""
