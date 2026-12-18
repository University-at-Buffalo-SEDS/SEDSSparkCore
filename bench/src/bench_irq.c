/* "irq": cycles from pending an interrupt in software to the first line of its
 * handler, on the board's free interrupt line (architectural NVIC registers). */
#include "sparkcore/bench.h"
#include "sparkcore/cortexm.h"

#define SAMPLES 1000u

static volatile uint32_t s_entered, s_seen;

void spk_bench_irq_handler(void)
{
    s_entered = SPK_DWT_CYCCNT;
    s_seen = 1u;
}

void spk_bench_irq(void)
{
    const spk_bench_port_t *p = spk_board()->bench_port;
    if (p == NULL || p->irq_number < 0) {
        spk_skip("the board names no free interrupt line (spk_bench_port_t.irq_number)");
        return;
    }
    const uint32_t n = (uint32_t)p->irq_number, word = n / 32u, bit = 1u << (n % 32u);
    SPK_NVIC_IPR8(n) = 0u; /* highest priority */
    SPK_NVIC_ICPR(word) = bit;
    SPK_NVIC_ISER(word) = bit;
    uint32_t low = UINT32_MAX, high = 0u, lost = 0u;
    uint64_t sum = 0u;
    spk_doing("pending IRQ %lu %u times", (unsigned long)n, SAMPLES);
    for (unsigned i = 0; i < SAMPLES; ++i) {
        s_seen = 0u;
        SPK_DSB();
        const uint32_t start = SPK_DWT_CYCCNT;
        SPK_NVIC_STIR = n;
        for (uint32_t spin = 0; s_seen == 0u && spin < 100000u; ++spin) {
        }
        if (s_seen == 0u) {
            lost++;
            continue;
        }
        const uint32_t c = s_entered - start;
        sum += c;
        if (c < low) low = c;
        if (c > high) high = c;
        if (i % 100u == 0u) spk_alive();
    }
    SPK_NVIC_ICER(word) = bit;
    if (!spk_check(lost == 0u, "the handler ran every time (%lu lost)", (unsigned long)lost)) return;
    const uint32_t hz = spk_board()->ops->cpu_hz();
    spk_bench_result("irq-latency-min", (int64_t)low * 1000, "cycles");
    spk_bench_result("irq-latency-avg", (int64_t)(sum * 1000u / SAMPLES), "cycles");
    spk_bench_result("irq-latency-max", (int64_t)high * 1000, "cycles");
    spk_bench_result("irq-latency-avg-time", spk_rate_milli(sum, (uint64_t)SAMPLES * hz, 1000000000u), "ns");
}
