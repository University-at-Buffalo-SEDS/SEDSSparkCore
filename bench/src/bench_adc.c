/* "adc": samples from the board's ADC into a buffer by DMA at its fastest
 * rate, then the CPU time to turn a block into min, max, mean and RMS. */
#include "sparkcore/bench.h"

#define SAMPLES 4096u

static uint16_t s_buf[SAMPLES] __attribute__((aligned(32)));
static volatile uint32_t s_sink;

static void stats(void *ctx)
{
    (void)ctx;
    uint32_t lo = 0xFFFFu, hi = 0u;
    uint64_t sum = 0u, squares = 0u;
    for (unsigned i = 0; i < SAMPLES; ++i) {
        const uint32_t v = s_buf[i];
        lo = v < lo ? v : lo;
        hi = v > hi ? v : hi;
        sum += v;
        squares += (uint64_t)v * v;
    }
    s_sink = lo + hi + (uint32_t)(sum / SAMPLES) + (uint32_t)(squares >> 20);
}

void spk_bench_adc(void)
{
    const spk_bench_port_t *p = spk_board()->bench_port;
    if (p == NULL || p->adc_capture == NULL || p->adc_max_rate_hz == 0u) {
        spk_skip("the board has no ADC capture hook");
        return;
    }
    const uint32_t hz = spk_board()->ops->cpu_hz();
    spk_doing("%u samples at %lu Hz", SAMPLES, (unsigned long)p->adc_max_rate_hz);
    const uint32_t start = spk_cycles();
    const uint32_t got = p->adc_capture(s_buf, SAMPLES, p->adc_max_rate_hz);
    const uint32_t cycles = spk_cycles() - start;
    if (!spk_check(got == SAMPLES, "%lu of %u samples arrived", (unsigned long)got, SAMPLES)) return;
    spk_bench_result("adc-rate", spk_rate_milli(got, cycles, hz), "sample/s");
    spk_bench_result("adc-rate-asked", (int64_t)p->adc_max_rate_hz * 1000, "sample/s");
    const spk_timing_t t = spk_bench_time(stats, NULL, 200u);
    spk_bench_result("block-stats", spk_bench_ns(t) / SAMPLES, "ns/sample");
}
