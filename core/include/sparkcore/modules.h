#pragma once
/* SparkCore test modules: the parts of a hardware test that are the same on
 * every board, behind small callbacks the board fills in. The board keeps
 * what is its own (pins, clocks, limits, wiring and the words of its checks
 * that name parts on its schematic). docs/modules.md lists them. */
#include "sparkcore/sparkcore.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ---- memory (modules/mem.c) */
/* March over a RAM block; every bit is written and read as 0 and as 1. Adds to
 * f->checked. The caller turns data caches off first if it wants the cells. */
void spk_mem_march(spk_fault_t *f, uintptr_t base, uint32_t bytes);
/* Single accesses on a memory window: walking 1 and 0 on the data lines, one
 * cell per address bit, byte writes (masking strobes). bus8: the memory has
 * an 8-bit bus, so failures name DQ lines. bytes: a power of two. */
void spk_mem_buses(uintptr_t base, uint32_t bytes, bool bus8);

/* ---- GPIO shorts (modules/pins.c): pins pulled up and down, then each one
 * driven low while the others are watched. Nothing may be plugged in. */
typedef enum {
    SPK_PIN_PULL_UP,
    SPK_PIN_PULL_DOWN,
    SPK_PIN_OPEN_DRAIN_LOW, /* open drain, output low, pull-up on */
    SPK_PIN_ANALOG,         /* left like this at the end */
} spk_pin_mode_t;
typedef struct {
    void *port;
    uint32_t bit;
    const char *label; /* as the board names it, e.g. "P3-1 (PE13)" */
} spk_pin_t;
typedef struct {
    void (*mode)(const spk_pin_t *pin, spk_pin_mode_t mode);
    bool (*high)(const spk_pin_t *pin);
} spk_pin_ops_t;
/* Checks one line per stuck pin and shorted pair, and a summary. Returns true
 * when nothing is stuck or shorted. */
bool spk_pins_shorts(const spk_pin_ops_t *ops, const spk_pin_t *pins, unsigned count);

/* ---- transceiver echo (modules/pins.c): a transceiver that returns what it
 * drives (CAN) must follow short dominant pulses and idle recessive. */
typedef struct {
    void (*drive)(bool high);
    bool (*sense)(void); /* true = high (recessive) */
    unsigned pulses;
    uint32_t low_us;  /* short: a transceiver times out a long dominant level */
    uint32_t gap_us;
} spk_echo_t;
typedef struct {
    unsigned recessive_ok, dominant_ok; /* of pulses */
} spk_echo_result_t;
spk_echo_result_t spk_echo(const spk_echo_t *echo);

/* ---- UART loop-back (modules/uart.c): bytes out and back through a jumper,
 * at every baud rate from the slowest to the most the UART can do. */
typedef struct {
    const char *name;        /* "UART4" */
    const uint32_t *bauds;   /* rising */
    unsigned count;
    uint32_t max_baud;       /* the UART's maximum: the last step must be it */
    bool (*setup)(uint32_t baud); /* configure, FIFO on; false on an error */
    void (*flush)(void);     /* drop what is in the receiver */
    /* Send 8 bytes back to back and read 8; unread bytes stay as given. */
    void (*transfer8)(const uint8_t out[8], uint8_t in[8]);
} spk_uart_loop_t;
/* 256 bytes at each rate; stops at the first rate that loses one. */
bool spk_uart_loop(const spk_uart_loop_t *uart);

/* ---- LEDs (modules/leds.c) */
typedef struct {
    unsigned count;                 /* channels, R, G, B per LED */
    const char *const *names;       /* one per channel */
    void (*set)(const uint8_t *duty); /* manual duties, 0..SPK_LED_FULL */
    bool (*random)(uint32_t *value); /* hardware RNG for the show; NULL: none */
} spk_leds_t;
/* Each channel blinks once, in order, for someone to watch. */
void spk_leds_blink(const spk_leds_t *leds, uint32_t blink_ms);
/* Light show: breathing through the colours, unicorn vomit (laps of the colour
 * wheel), then random colours from the RNG. */
void spk_leds_show(const spk_leds_t *leds, unsigned unicorn_laps, uint32_t random_ms, uint32_t random_step_ms);

#ifdef __cplusplus
}
#endif
