#pragma once
/* SparkCore: what a test uses (docs/protocol.md has the text it produces).
 *
 * A test fails if any spk_check() was false; it is skipped if it called
 * spk_skip() and nothing failed. Every line goes to the board's text link
 * (SWD by default), and every one of them tells the watchdog the test is
 * still making progress. */
#include "sparkcore/port.h"

#ifdef __cplusplus
extern "C" {
#endif

#define SPARKCORE_VERSION "0.1.1"

#define SPK_PRINTF(a, b) __attribute__((format(printf, a, b)))

void spk_printf(const char *fmt, ...) SPK_PRINTF(1, 2);
bool spk_check(bool ok, const char *fmt, ...) SPK_PRINTF(2, 3);
/* What the test does next, when it takes longer than a moment. It has no
 * result of its own: the next spk_check() reports that. */
void spk_doing(const char *fmt, ...) SPK_PRINTF(1, 2);
void spk_info(const char *fmt, ...) SPK_PRINTF(1, 2);
/* A fault the board works without: shown, but the test still passes. */
void spk_warn(const char *fmt, ...) SPK_PRINTF(1, 2);
void spk_skip(const char *fmt, ...) SPK_PRINTF(1, 2);
/* A measured value for the saved run: "  val   name = 1.234 unit". */
void spk_value(const char *name, int64_t milli, const char *unit);

/* "1234 good, 0 bad words": the live view adds these up. */
#define SPK_WORDS_FMT "%lu good, %lu bad words"
#define SPK_WORDS(f) (unsigned long)((f)->checked - (f)->errors), (unsigned long)(f)->errors
/* Prints address, data and suspect-bit details when f has errors. bus8: the
 * memory has an 8-bit bus, so name DQ lines. */
bool spk_check_faults(const spk_fault_t *f, bool bus8, const char *what);
void spk_fault_details(const spk_fault_t *f, bool bus8);

/* Tells the watchdog the test is still making progress (needed at least every
 * few seconds; spk_printf() and friends call it). */
void spk_alive(void);
/* Is the test called name part of this image? */
bool spk_test_in_image(const char *name);
/* Did the test pass since this boot (not before a watchdog reset)? Benchmarks
 * that use hardware a test sets up check this. */
bool spk_test_ran(const char *name);
uint32_t spk_millis(void);
uint32_t spk_cycles(void);
void spk_delay_us(uint32_t us);
void spk_delay_ms(uint32_t ms); /* feeds the watchdog */

/* ---- clock sweeps. Recorded over a watchdog reset, so a stall is reported
 * with its clock. headroom: faster than the firmware needs to run this part, so
 * a failure or stall there is a limit and not a fault. Enter headroom only when
 * everything else in the test has passed. */
void spk_sweep_step(uint32_t khz, bool headroom);
void spk_sweep_passed(uint32_t khz);
#define SPK_MHZ_FMT "%lu.%lu MHz"
#define SPK_MHZ(khz) (unsigned long)((khz) / 1000u), (unsigned long)((khz) % 1000u / 100u)

/* "1.234 V" from millivolts. */
#define SPK_V_FMT "%s%ld.%03ld V"
#define SPK_V(mv) ((mv) < 0 ? "-" : ""), (long)(((mv) < 0 ? -(mv) : (mv)) / 1000), \
                  (long)(((mv) < 0 ? -(mv) : (mv)) % 1000)

/* ---- the generic sweep (modules/sweep.c): every bus from its slowest step
 * to the most its hardware supports, stopping at the first failure. */
typedef enum {
    SPK_STEP_PASS,
    SPK_STEP_FAIL,
    SPK_STEP_STOP, /* stop here without a failure (e.g. the part has no faster mode) */
} spk_step_t;

typedef struct {
    const char *what;      /* "SD bus", for the message when the steps are wrong */
    const uint32_t *rates; /* rising; any unit */
    unsigned count;
    uint32_t max_rate;     /* the hardware's maximum: the last step must be it */
    unsigned must_pass;    /* steps [0, must_pass) fail the test; the rest only find the limit */
    bool khz;              /* rates are kHz: record them with spk_sweep_step()/spk_sweep_passed() */
    spk_step_t (*step)(void *ctx, unsigned index); /* prints its own check */
    void *ctx;
} spk_sweep_t;
/* Steps passed. The steps are checked first: not rising, or not ending at
 * max_rate, fails the test without touching the hardware. */
unsigned spk_sweep(const spk_sweep_t *sweep);

#ifdef __cplusplus
}
#endif
