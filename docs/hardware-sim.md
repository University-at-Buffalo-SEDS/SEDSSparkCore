# Checks in a simulator

The first version was checked in Renode 1.16.1, with the STM32H7 models of the
SEDS FirmwareSimulator (OCTOSPI with HyperFlash
and HyperRAM, IWDG1 with its reset flag, HASH, RNG, the RTC handshake, USART2
and the board's register guards). Renode ran sealed off (bwrap, no network). No
board, probe or serial port was used.

## H7 HwTest against the SparkCore port

Both images were built with all 14 tests: H7-Prototype's own `HwTest/` (at
91f7363) and `boards/h7-prototype` here (SparkCore 0.1; the port is now only
in H7-Prototype/HwTest). Each ran for 40 s of simulated time,
and USART2 was recorded. The simulator has no TIM7, so the LED engine
never feeds the watchdog. Every test that takes longer than the watchdog's
4 s is cut off and reported as hung, and both images start again after a
reset in their final loop. Both went through every test twice.

Apart from the new `HWTEST BOARD:` line and the live ADC/DAC values, the two
recordings differ in only three ways, and the differences are the same in both
passes:

- the size of the free AXI SRAM that the h7 test marches over, because the
  images differ in size (283 against 282 KiB);
- `all three LEDs together` against `all LEDs together`;
- `[uart] FAIL (716 ms)` against `(715 ms)`.

Everything else matches line by line: every check, every hang that the
watchdog caught with its `HWTEST RESUME` (h7, rtc, leds and led-fun, all
caused by the missing TIM7), the summary and `HWTEST RESULT: FAIL (1 passed, 12 failed, 1 skipped)`. The
board's register guards counted no writes from either image. The host tool parses the
recording into a saved run (`sparkcore.py parse`).

## What the simulator does not cover

The results above say nothing about the hardware. They only show that the two
images behave the same against the same models. Not modelled:

- TIM7, so the watchdog is never fed (see above);
- CRYP and CRC;
- the 25 MHz oscillator and PLL1, so no clock sweeps run;
- the ADC, DAC, timers and DMA, the backup SRAM, the SD card, the CAN bus, the
  USB host and the RTC calendar;
- option bytes.

Because tests fail, the benchmarks were skipped, and they did not run in the
simulator. Their reference code is checked on the host (`tests/test_native.py`).
The Thermocouple U535 skeleton (SparkCore 0.1; removed in 0.2, the board's
real port is Thermocouple-prototype/HwTest) was built, but it was not run in a
simulator.
