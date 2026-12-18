/* "cpu": SparkMark iterations per second, and per MHz of core clock. */
#include "sparkcore/bench.h"

static uint32_t s_bad;

static void one(void *ctx)
{
    (void)ctx;
    if (spk_sparkmark_iteration(SPK_SPARKMARK_SEED) != SPK_SPARKMARK_CHECK) s_bad++;
}

void spk_bench_cpu(void)
{
    s_bad = 0u;
    spk_doing("SparkMark (list, matrix, state machine, CRC) for 2 s");
    const spk_timing_t t = spk_bench_time(one, NULL, 2000u);
    const uint32_t hz = spk_board()->ops->cpu_hz();
    spk_check(s_bad == 0u, "SparkMark check value right in %lu of %lu iterations", (unsigned long)(t.runs - s_bad),
              (unsigned long)t.runs);
    const int64_t per_s = spk_rate_milli(t.runs, t.cycles, hz);
    spk_bench_result("sparkmark", per_s, "iter/s");
    spk_bench_result("sparkmark-per-mhz", per_s * 1000 / (int64_t)(hz / 1000u), "iter/s/MHz");
    spk_bench_result("core-clock", (int64_t)hz / 1000, "kHz");
}
