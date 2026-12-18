#pragma once
/* SparkCore: the hardware-independent part (no HAL, no device header). Unit
 * tested on the host (tests/test_native.py, tests/native/pure_harness.c). */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---- memory faults */
typedef struct {
    uint32_t checked; /* words read and compared, good and bad */
    uint32_t errors;
    uint32_t bad_bits; /* OR of expected ^ got over every bad word */
    uint32_t first_addr, first_expected, first_got;
} spk_fault_t;

/* Distinct for every word address (a bijection), so an address line that is
 * stuck, shorted or missing shows up as a mismatch. */
uint32_t spk_pattern(uint32_t addr);
void spk_fault_note(spk_fault_t *f, uint32_t addr, uint32_t expected, uint32_t got);
/* Folds the bad bits of 32-bit words onto an 8-bit bus: bit n = DQn suspect. */
uint8_t spk_fault_dq_lines(const spk_fault_t *f);

/* ---- sweeps: every bus goes from its slowest step to the most the hardware
 * supports. True when rates[] rises strictly and its last step is max_rate
 * (0: the maximum is not checked). */
bool spk_rates_rising(const uint32_t *rates, size_t count, uint32_t max_rate);

/* ---- RGB LEDs. Duties are 0..SPK_LED_FULL, three channels (R, G, B) per LED,
 * count channels in all (a multiple of 3, at most SPK_LED_MAX). */
#define SPK_LED_FULL 128u
#define SPK_LED_MAX 24u
typedef enum {
    SPK_LED_MANUAL = 0,  /* duties set by the caller */
    SPK_LED_RUNNING,     /* blue, slow breath */
    SPK_LED_PASS,        /* green, slow breath */
    SPK_LED_FAIL,        /* red, fast blink */
    SPK_LED_INCOMPLETE,  /* amber, slow breath: something was skipped */
    SPK_LED_UNICORN,     /* round the colour wheel for ever: spk_unicorn() */
} spk_led_mode_t;
#define SPK_BREATH_MS 2000u

/* 0..SPK_LED_FULL: up and down once per period, squared so it looks even. */
uint8_t spk_breath(uint32_t ms, uint32_t period_ms);
/* Mixed colours, in the order the leds tests show them. */
#define SPK_COLOUR_COUNT 7u
const char *spk_colour_name(unsigned colour);
/* Every LED in one colour. */
void spk_colour(unsigned colour, uint8_t level, uint8_t *duty, unsigned count);
/* Unicorn vomit: all LEDs alike drift round the colour wheel, once per period,
 * without fading (one colour is always full on). */
#define SPK_UNICORN_MS 12000u
void spk_unicorn(uint32_t ms, uint8_t *duty, unsigned count);
/* The colour of one RGB LED out of a random number. The strongest of red, green
 * and blue is full on and the weakest off: never dark, never pale. */
void spk_random_colour(uint32_t random, uint8_t rgb[3]);
/* Duties for an automatic mode (leaves duty alone for SPK_LED_MANUAL). */
void spk_led_effect(spk_led_mode_t mode, uint32_t ms, uint8_t *duty, unsigned count);

/* ---- results */
typedef enum {
    SPK_NOT_RUN = 0,
    SPK_RUNNING,
    SPK_PASS,
    SPK_FAIL,
    SPK_SKIP,
    SPK_HUNG, /* the watchdog reset the board during this test; counts as failed */
} spk_result_t;
const char *spk_result_name(uint8_t result);
/* FAIL if anything failed or hung, else INCOMPLETE if anything was skipped
 * or not run, else PASS. */
const char *spk_verdict(const uint8_t *results, size_t count);
/* The first test that keeps the benchmarks from running (not PASS), or -1. */
int spk_bench_blocker(const uint8_t *results, size_t count);

static inline bool spk_within(int32_t value, int32_t target, int32_t tolerance)
{
    return value >= target - tolerance && value <= target + tolerance;
}

/* ---- numbers for the report (newlib-nano prints no floats) */
/* "1234.567" from thousandths; out has room for 24 characters. */
void spk_milli_text(int64_t milli, char out[24]);
/* value * 1000 / seconds, from a count of something done in `cycles` of a
 * `hz` clock; 0 when no time passed. Rounds down, saturates. */
int64_t spk_rate_milli(uint64_t amount, uint64_t cycles, uint32_t hz);

#ifdef __cplusplus
}
#endif
