/* "storage": SD card block write and read in scratch blocks the board names
 * (put back afterwards), and file system writes when the board has a hook. */
#include "sparkcore/bench.h"

#include <string.h>

#define BLOCKS 16u /* 8 KiB per transfer */
#define ROUNDS 8u
#define BYTES (BLOCKS * 512u)

static uint8_t s_saved[BYTES] __attribute__((aligned(32)));
static uint8_t s_data[BYTES] __attribute__((aligned(32)));
static uint8_t s_back[BYTES] __attribute__((aligned(32)));

void spk_bench_storage(void)
{
    const spk_bench_port_t *p = spk_board()->bench_port;
    const uint32_t hz = spk_board()->ops->cpu_hz();
    bool any = false;
    if (p != NULL && p->block_read != NULL && p->block_write != NULL && p->block_scratch != NULL) {
        any = true;
        const uint32_t first = p->block_scratch(BLOCKS);
        if (first == UINT32_MAX) {
            spk_skip("no card, or no scratch blocks on it");
        } else if (spk_check(p->block_read(first, s_saved, BLOCKS), "save %u scratch blocks", BLOCKS)) {
            for (unsigned i = 0; i < BYTES; ++i) s_data[i] = (uint8_t)(i * 7u + 3u);
            bool ok = true;
            uint32_t write = 0u, read = 0u;
            for (unsigned r = 0; ok && r < ROUNDS; ++r) {
                s_data[0] = (uint8_t)r;
                uint32_t t0 = spk_cycles();
                ok = p->block_write(first, s_data, BLOCKS);
                write += spk_cycles() - t0;
                t0 = spk_cycles();
                ok = ok && p->block_read(first, s_back, BLOCKS);
                read += spk_cycles() - t0;
                ok = ok && memcmp(s_data, s_back, BYTES) == 0;
                spk_alive();
            }
            if (spk_check(ok, "%u rounds of 8 KiB written and read back", ROUNDS)) {
                spk_bench_result("sd-write", spk_rate_milli((uint64_t)BYTES * ROUNDS, write, hz) / 1000, "kB/s");
                spk_bench_result("sd-read", spk_rate_milli((uint64_t)BYTES * ROUNDS, read, hz) / 1000, "kB/s");
            }
            spk_check(p->block_write(first, s_saved, BLOCKS) && p->block_read(first, s_back, BLOCKS) &&
                          memcmp(s_saved, s_back, BYTES) == 0,
                      "put the original data back");
        }
    }
    if (p != NULL && p->file_write != NULL) {
        any = true;
        for (unsigned i = 0; i < BYTES; ++i) s_data[i] = (uint8_t)(i * 5u + 1u);
        const uint32_t t0 = spk_cycles();
        const bool ok = p->file_write(s_data, BYTES, 512u);
        const uint32_t c = spk_cycles() - t0;
        if (spk_check(ok, "file system: %u bytes written to a scratch file", BYTES))
            spk_bench_result("file-write", spk_rate_milli(BYTES, c, hz) / 1000, "kB/s");
    }
    if (!any) spk_skip("the board has no block device or file system hook");
}
