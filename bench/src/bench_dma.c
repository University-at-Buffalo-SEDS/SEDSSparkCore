/* "dma": the board's memory-to-memory DMA against memcpy over the same buffers. */
#include "sparkcore/bench.h"

#include <string.h>

static const spk_bench_port_t *s_p;
static bool s_ok;

static void by_dma(void *ctx)
{
    (void)ctx;
    s_ok = s_p->dma_copy(s_p->dma_dst, s_p->dma_src, s_p->dma_len) && s_ok;
}

static void by_cpu(void *ctx)
{
    (void)ctx;
    memcpy(s_p->dma_dst, s_p->dma_src, s_p->dma_len);
}

void spk_bench_dma(void)
{
    s_p = spk_board()->bench_port;
    if (s_p == NULL || s_p->dma_copy == NULL || s_p->dma_len == 0u) {
        spk_skip("the board has no DMA copy hook");
        return;
    }
    uint8_t *src = s_p->dma_src, *dst = s_p->dma_dst;
    for (size_t i = 0; i < s_p->dma_len; ++i) {
        src[i] = (uint8_t)(i * 13u + 1u);
        dst[i] = 0u;
    }
    s_ok = s_p->dma_copy(dst, src, s_p->dma_len);
    if (!spk_check(s_ok && memcmp(dst, src, s_p->dma_len) == 0, "DMA copies %lu bytes correctly", (unsigned long)s_p->dma_len))
        return;
    spk_timing_t t = spk_bench_time(by_dma, NULL, 200u);
    spk_check(s_ok, "DMA: no errors while measuring");
    spk_bench_result("dma-copy", spk_bench_mbps(t, (uint32_t)s_p->dma_len), "MB/s");
    t = spk_bench_time(by_cpu, NULL, 200u);
    spk_bench_result("memcpy", spk_bench_mbps(t, (uint32_t)s_p->dma_len), "MB/s");
}
