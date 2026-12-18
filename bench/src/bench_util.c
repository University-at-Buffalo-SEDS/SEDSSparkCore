#include "sparkcore/bench.h"

void spk_bench_result(const char *metric, int64_t milli, const char *unit)
{
    char number[24];
    spk_milli_text(milli, number);
    spk_printf("  bench %s = %s %s\r\n", metric, number, unit);
}

spk_timing_t spk_bench_time(void (*fn)(void *ctx), void *ctx, uint32_t min_ms)
{
    const spk_board_t *b = spk_board();
    const uint64_t want = (uint64_t)b->ops->cpu_hz() / 1000u * min_ms;
    spk_timing_t t = {0, 0};
    do {
        const uint32_t start = b->ops->cycles();
        fn(ctx);
        t.cycles += b->ops->cycles() - start; /* one run must stay below 2^32 cycles */
        t.runs++;
        spk_alive();
    } while (t.cycles < want && t.runs < 0x7FFFFFFFu);
    return t;
}

int64_t spk_bench_mbps(spk_timing_t t, uint32_t bytes)
{
    return spk_rate_milli((uint64_t)bytes * t.runs, t.cycles, spk_board()->ops->cpu_hz()) / 1000000;
}

int64_t spk_bench_ns(spk_timing_t t)
{
    if (t.runs == 0u) return 0;
    /* cycles per run * 10^12 / hz, in thousandths of a nanosecond */
    const uint32_t hz = spk_board()->ops->cpu_hz();
    return spk_rate_milli(t.cycles, (uint64_t)t.runs * hz, 1000000000u);
}
