# Test modules and the reporting API

A board's test function uses the reporting calls of `sparkcore/sparkcore.h`
and, where they fit, the modules of `sparkcore/modules.h`. A module does the
generic part of a test; the board passes in what is specific (pins, rates,
callbacks for its HAL).

## Reporting (`sparkcore/sparkcore.h`)

| call | line | effect |
|---|---|---|
| `spk_check(ok, fmt, ...)` | `  ok    ` / `  FAIL  ` | a failed check fails the test; returns ok |
| `spk_doing(fmt, ...)` | `  ..    ` | something that takes time; the host times it |
| `spk_info(fmt, ...)` | `  --    ` | information (`LIMIT: ...` marks a found limit) |
| `spk_warn(fmt, ...)` | `  warn  ` | worth a look, does not fail |
| `spk_skip(fmt, ...)` | `  skip  ` | the test cannot run here: SKIP (unless something failed) |
| `spk_value(name, milli, unit)` | `  val   ` | a measured value, saved with the run and compared |
| `spk_check_faults(f, bus8, what)` | | memory fault summary (`N good, M bad words`, DQ lines) |
| `spk_alive()` | | progress: lets the board feed the watchdog |
| `spk_delay_ms`, `spk_delay_us` | | delays (`spk_delay_ms` keeps the watchdog fed) |
| `spk_test_in_image(name)` | | is another test in this image (e.g. set-up it needs) |

## Sweeps

```c
static spk_step_t step(void *ctx, unsigned i);   /* PASS, FAIL or STOP (no faster mode here) */
const spk_sweep_t sweep = {.what = "SD bus", .rates = khz, .count = 4, .max_rate = 50000,
                           .must_pass = 4, .khz = true, .step = step, .ctx = &ctx};
spk_sweep(&sweep);   /* returns how many steps passed */
```

`spk_sweep()` first checks that the rates rise and end at exactly `max_rate`
(the most the hardware supports, as in `board.json`), and fails the test
otherwise. It records each step in the report block, so a stall during a step
is reported after the watchdog reset with the clock it stalled at; steps above
`must_pass` (beyond what the firmware itself uses) mark the limit instead of
failing. The summary line says `passed up to X MHz` for kHz sweeps. Clock
sweeps that need special handling (the H7 core clock, the HyperBus memories)
use `spk_sweep_step()`/`spk_sweep_passed()` directly.

## Modules

| module | call | what |
|---|---|---|
| memory (`mem.c`) | `spk_mem_march(&f, base, bytes)` | march over a RAM window with an address-unique pattern |
| | `spk_mem_buses(base, bytes, bus8)` | walking 1/0 on the data lines, one cell per address bit, byte strobes; names DQ lines on an 8-bit bus |
| GPIO shorts (`pins.c`) | `spk_pins_shorts(&ops, pins, n)` | each pin pulled up and down (stuck/short to GND or 3V3), then each one driven low against the others pulled up (shorts between pins). Pins are only pulled weakly or driven low. |
| echo (`pins.c`) | `spk_echo(&echo)` | short pulses on a drive pin read back on a sense pin (CAN transceiver echo) |
| UART loop (`uart.c`) | `spk_uart_loop(&uart)` | bytes out and back through a jumper at every baud rate from the slowest to the most the UART can do |
| LEDs (`leds.c`) | `spk_leds_blink(&leds, ms)` | each LED blinks once, in order, for a check by eye |
| | `spk_leds_show(&leds, laps, ms, step)` | the light show: breathing through the colours, rainbow laps, random colours from the board's RNG |

The H7 port uses all of them; see `boards/h7-prototype/src`.
