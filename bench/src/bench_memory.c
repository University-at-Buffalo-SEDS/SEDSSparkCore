/* "memory": read, write and exec speed of every region the board lists
 * (spk_board_t.regions), with the caches on, and off where the board can
 * switch them. */
#include "sparkcore/bench.h"
#include "sparkcore/cortexm.h"

#include <string.h>

#define EXEC_BODY 512u /* instructions per loop in exec_kernel.S */
#define EXEC_LOOPS 2000u

extern const uint8_t spk_exec_kernel_start[], spk_exec_kernel_end[];
typedef uint32_t (*kernel_t)(uint32_t loops);

typedef struct {
    uintptr_t base;
    uint32_t bytes;
    uint32_t sink;
    kernel_t kernel;
} job_t;

static void read_words(void *ctx)
{
    job_t *j = ctx;
    const volatile uint32_t *p = (const volatile uint32_t *)j->base;
    uint32_t sum = 0;
    for (uint32_t i = 0; i < j->bytes / 4u; i += 8u)
        sum += p[i] + p[i + 1u] + p[i + 2u] + p[i + 3u] + p[i + 4u] + p[i + 5u] + p[i + 6u] + p[i + 7u];
    j->sink += sum;
}

static void write_words(void *ctx)
{
    job_t *j = ctx;
    volatile uint32_t *p = (volatile uint32_t *)j->base;
    const uint32_t v = j->sink;
    for (uint32_t i = 0; i < j->bytes / 4u; i += 8u) {
        p[i] = v;
        p[i + 1u] = v;
        p[i + 2u] = v;
        p[i + 3u] = v;
        p[i + 4u] = v;
        p[i + 5u] = v;
        p[i + 6u] = v;
        p[i + 7u] = v;
    }
    SPK_DSB();
}

static void exec_kernel(void *ctx)
{
    job_t *j = ctx;
    j->sink += j->kernel(EXEC_LOOPS);
}

static void metric(const char *region, const char *what, int64_t milli, const char *unit)
{
    char name[48];
    size_t n = 0;
    for (const char *p = region; *p != '\0' && n < 30u; ++p) name[n++] = *p == ' ' ? '-' : *p;
    name[n++] = '.';
    for (const char *p = what; *p != '\0' && n < sizeof(name) - 1u; ++p) name[n++] = *p;
    name[n] = '\0';
    spk_bench_result(name, milli, unit);
}

static void measure(const spk_mem_region_t *r, uintptr_t code, const char *suffix)
{
    job_t j = {.base = r->base, .bytes = r->size & ~31u, .sink = 0x5A5A5A5Au, .kernel = NULL};
    if (code >= r->base && code < r->base + r->size && (r->flags & SPK_MEM_WRITE) != 0u)
        j.bytes = (uint32_t)(code - r->base) & ~31u; /* stop short of the copied code */
    char what[24];
    if ((r->flags & SPK_MEM_READ) != 0u && j.bytes >= 32u) {
        const spk_timing_t t = spk_bench_time(read_words, &j, 150u);
        strcpy(what, "read");
        strcat(what, suffix);
        metric(r->name, what, spk_bench_mbps(t, j.bytes), "MB/s");
    }
    if ((r->flags & SPK_MEM_WRITE) != 0u && j.bytes >= 32u) {
        const spk_timing_t t = spk_bench_time(write_words, &j, 150u);
        strcpy(what, "write");
        strcat(what, suffix);
        metric(r->name, what, spk_bench_mbps(t, j.bytes), "MB/s");
    }
    if (code != 0u) {
        j.kernel = (kernel_t)(code | 1u); /* Thumb */
        const spk_timing_t t = spk_bench_time(exec_kernel, &j, 150u);
        strcpy(what, "exec");
        strcat(what, suffix);
        /* million instructions per second of the straight-line body */
        metric(r->name, what, spk_rate_milli((uint64_t)EXEC_BODY * EXEC_LOOPS * t.runs, t.cycles, spk_board()->ops->cpu_hz()) / 1000000,
               "MIPS");
    }
}

/* Where the exec kernel runs in this region: copied in, placed by the board,
 * or already there (the image runs from it); 0 when it cannot run there. */
static uintptr_t code_in(const spk_mem_region_t *r)
{
    const uint32_t len = (uint32_t)(spk_exec_kernel_end - spk_exec_kernel_start);
    const uintptr_t here = (uintptr_t)spk_exec_kernel_start;
    if ((r->flags & SPK_MEM_EXEC) == 0u) return 0u;
    if (here >= r->base && here + len <= r->base + r->size) return here;
    if ((r->flags & SPK_MEM_WRITE) != 0u && r->size >= len) {
        const uintptr_t at = (r->base + r->size - len) & ~(uintptr_t)7u; /* at the end: read/write stay below */
        memcpy((void *)at, spk_exec_kernel_start, len);
        SPK_DSB();
        SPK_ISB();
        return at;
    }
    if (r->place_code != NULL) return r->place_code(spk_exec_kernel_start, len);
    return 0u;
}

void spk_bench_memory(void)
{
    const spk_board_t *b = spk_board();
    if (b->region_count == 0u) {
        spk_skip("the board lists no memory regions");
        return;
    }
    for (unsigned i = 0; i < b->region_count; ++i) {
        const spk_mem_region_t *r = &b->regions[i];
        if (r->requires != NULL && !spk_test_ran(r->requires)) {
            spk_info("%s: not measured, needs test '%s' to have passed since this boot", r->name, r->requires);
            continue;
        }
        spk_doing("%s: %lu KiB at 0x%08lX", r->name, (unsigned long)(r->size / 1024u), (unsigned long)r->base);
        if (r->prepare != NULL && !r->prepare()) {
            spk_warn("%s: could not be set up; not measured", r->name);
            continue;
        }
        uintptr_t code;
        if (b->ops->caches != NULL) {
            b->ops->caches(false); /* code copied in with the data cache off needs no cleaning */
            code = code_in(r);
            measure(r, code, "-uncached");
            b->ops->caches(true); /* invalidates the instruction cache */
            measure(r, code, "");
        } else {
            code = code_in(r);
            measure(r, code, "");
        }
        if ((r->flags & SPK_MEM_EXEC) != 0u && code == 0u)
            spk_info("%s: exec not measured (the board cannot put code there)", r->name);
        if (r->finish != NULL) r->finish();
    }
}
