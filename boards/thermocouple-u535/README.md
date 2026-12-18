# Thermocouple U535: SparkCore skeleton port

A minimal port for the Thermocouple board (STM32U535, Cortex-M33) that checks
the SparkCore port API fits a second, different board. It builds for
cortex-m33 with arm-none-eabi-gcc against a Thermocouple-prototype checkout
(CMSIS headers, start-up file, system file, toolchain file) and uses CMSIS
registers only, no HAL. Thermocouple-prototype is not changed and keeps its
own HwTest.

```sh
cmake -S boards/thermocouple-u535 -B build/tc -G Ninja \
      -DTC_ROOT=/path/to/Thermocouple-prototype \
      -DCMAKE_TOOLCHAIN_FILE=/path/to/Thermocouple-prototype/cmake/gcc-arm-none-eabi.cmake
cmake --build build/tc
```

Power the board as `Thermocouple-prototype/docs/hardware-tests.md` says.

## What is here

- `src/port.c`: every required port operation, the SWD link at
  `BOARD_RAM_SWD_LINK` (0x20000400), the report block at `BOARD_RAM_HWTEST`
  (0x20000200, its own linker region), IWDG with the alive feed from SysTick,
  ICACHE on/off, memory regions (free SRAM, SRAM4, flash), the FMAC interrupt
  line for the latency benchmark.
- `src/tests.c`: `mcu` (device ID 0x455, flash size, unique ID, march over the
  free SRAM) and `can` (transceiver echo with `spk_echo`; TXD and RXD are
  crossed on this board, so PB8 drives and PB9 senses).
- Benchmarks cpu, memory, crypto (software), math, irq.

## What a full port adds

| Thermocouple HwTest | SparkCore port |
|---|---|
| CubeMX `SystemClock_Config` (HSE 16 MHz, PLL1 96 MHz) and `board_init()` | call them from `main()` before `spk_run()`; `cpu_hz` then reports 96 MHz |
| tests mcu lse adc supply input cj can gpio usb | each as `test_<name>_run()`, described in board.json; `gpio` can use `spk_pins_shorts` |
| its own swd_link (2 channels each way, host beat at 120) | SparkCore's link (the host reads both layouts) or `NO_SWD_LINK` and its own `write` |
| HASH unit | `spk_bench_port_t.sha256_hw` |
| ADS122S14 and ADC sweeps | `spk_sweep` with the rates in board.json "buses" |

The skeleton runs on the reset clock (MSIS 4 MHz) because the clock set-up is
the board's code; nothing here has been run on hardware.
