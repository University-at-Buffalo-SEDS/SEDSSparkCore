# Safety rules

SparkCore runs on real flight hardware. These rules are part of the framework,
not of a board; ports must keep them and the host tests check them. They
hold for every board. A rule that comes from one board's circuit belongs to
that board's repository and its own tests, not to SparkCore.

## Option bytes are never written

Nothing in SparkCore writes option bytes, not even "temporarily": no option
key, no option control register, no HAL option-byte call, and the host tool's
flash command refuses option-byte, read-protection and erase (`-e all`)
arguments, so the provisioning record and persist sectors are never mass-erased. The H7 core
clock sweep goes to 550 MHz only when CPUFREQ_BOOST is already set; the test
reads `FLASH->OPTSR2_CUR` and otherwise stops at the firmware's 520 MHz with a
LIMIT line. `tests/test_safety.py` checks the sources of every board (only `OPTSR*_CUR`
reads are allowed) and, with `SPARKCORE_IMAGES`, the images for the option
keys.

## Sweeps go slowest to fastest, up to the hardware's maximum

Every bus is swept from its slowest step to the most the hardware supports.
The maximum is in `board.json` ("buses"), `spk_sweep()` refuses a table that
does not rise to exactly that maximum, and `tests/test_ports.py` checks the
H7 tables against the manifest. Steps above what the firmware itself uses mark
the limit when they stall; they never fail a board that works at its own
clock.

## Board supply

Each board's README says how it must be powered. H7 Prototype: through J13
with 6 to 8.4 V, never above 10 V.

## No hardware in the tests

The host tests use no board, probe, serial port or OpenOCD. The SWD link is
tested against the firmware code compiled for the host with a stand-in for
OpenOCD's memory access.
