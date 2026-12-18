/* Runner: reporting, the report block that survives a watchdog reset, the
 * tests, the benchmarks and the final loop. The text it prints is the result
 * protocol (docs/protocol.md) that host/sparkcore/protocol.py reads. */
#include "sparkcore/sparkcore.h"
#include "sparkcore/cortexm.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static const spk_board_t *s_board;
static bool s_failed, s_skipped;

#define B s_board
#define OPS (s_board->ops)
#define REPORT (s_board->report)
#define REPORT_MAGIC (0x53504B31u ^ (uint32_t)B->test_count ^ ((uint32_t)B->bench_count << 8)) /* "SPK1" */

const spk_board_t *spk_board(void)
{
    return s_board;
}

/* ------------------------------------------------------------------ reporting */

void spk_alive(void)
{
    OPS->alive(OPS->millis());
}

uint32_t spk_millis(void)
{
    return OPS->millis();
}

uint32_t spk_cycles(void)
{
    return OPS->cycles();
}

void spk_delay_us(uint32_t us)
{
    const uint32_t start = OPS->cycles();
    const uint32_t cycles = us * (OPS->cpu_hz() / 1000000u);
    while (OPS->cycles() - start < cycles) {
    }
}

void spk_delay_ms(uint32_t ms)
{
    /* At least ms whole milliseconds, as HAL_Delay(): the first tick may come at once. */
    const uint32_t start = OPS->millis(), wait = ms < UINT32_MAX ? ms + 1u : ms;
    while (OPS->millis() - start < wait) spk_alive();
}

static void write_text(const char *s, size_t n)
{
    spk_alive();
    OPS->write(s, n);
}

static void vprint(const char *prefix, const char *fmt, va_list ap)
{
    char line[200];
    size_t n = strlen(prefix);
    memcpy(line, prefix, n);
    const int m = vsnprintf(line + n, sizeof(line) - n - 2u, fmt, ap);
    if (m > 0) {
        n += (size_t)m;
        if (n > sizeof(line) - 3u) n = sizeof(line) - 3u;
    }
    if (prefix[0] != '\0') {
        line[n++] = '\r';
        line[n++] = '\n';
    }
    write_text(line, n);
}

void spk_printf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint("", fmt, ap);
    va_end(ap);
}

bool spk_check(bool ok, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint(ok ? "  ok    " : "  FAIL  ", fmt, ap);
    va_end(ap);
    if (!ok) s_failed = true;
    return ok;
}

void spk_doing(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint("  ..    ", fmt, ap);
    va_end(ap);
}

void spk_info(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint("  --    ", fmt, ap);
    va_end(ap);
}

void spk_warn(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint("  warn  ", fmt, ap);
    va_end(ap);
}

void spk_skip(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprint("  skip  ", fmt, ap);
    va_end(ap);
    s_skipped = true;
}

void spk_value(const char *name, int64_t milli, const char *unit)
{
    char number[24];
    spk_milli_text(milli, number);
    spk_printf("  val   %s = %s %s\r\n", name, number, unit);
}

void spk_fault_details(const spk_fault_t *f, bool bus8)
{
    if (f->errors == 0u) return;
    spk_info("first at 0x%08lX: expected 0x%08lX, read 0x%08lX; bad bits 0x%08lX", (unsigned long)f->first_addr,
             (unsigned long)f->first_expected, (unsigned long)f->first_got, (unsigned long)f->bad_bits);
    const uint8_t dq = spk_fault_dq_lines(f);
    if (bus8 && dq == 0xFFu) {
        spk_info("every data line is affected: suspect power, reset, clock, chip select or strobe");
    } else if (bus8) {
        char list[8 * 4 + 1];
        size_t n = 0;
        for (unsigned i = 0; i < 8u; ++i)
            if (dq & (1u << i)) n += (size_t)snprintf(list + n, sizeof(list) - n, " DQ%u", i);
        spk_info("suspect data lines:%s", list);
    }
}

bool spk_check_faults(const spk_fault_t *f, bool bus8, const char *what)
{
    const bool ok = spk_check(f->errors == 0u, "%s: " SPK_WORDS_FMT, what, SPK_WORDS(f));
    spk_fault_details(f, bus8);
    return ok;
}

/* ------------------------------------------------------------------ report block */

static void flush(void)
{
    if (OPS->report_flush != NULL) OPS->report_flush(REPORT, sizeof(*REPORT));
}

static void report_set(uint32_t index, uint8_t result)
{
    REPORT->current = index;
    if (index < SPK_MAX_TESTS) REPORT->results[index] = result;
    flush();
}

void spk_sweep_step(uint32_t khz, bool headroom)
{
    REPORT->sweep_khz = khz;
    REPORT->headroom_result = headroom ? (s_failed ? SPK_FAIL : s_skipped ? SPK_SKIP : SPK_PASS) : 0u;
    flush();
}

void spk_sweep_passed(uint32_t khz)
{
    const uint32_t i = REPORT->current;
    if (i < SPK_MAX_TESTS && i < B->test_count && khz > REPORT->passed_khz[i]) REPORT->passed_khz[i] = khz;
    spk_sweep_step(0u, false);
}

static void report_reset(void)
{
    memset((void *)REPORT, 0, sizeof(*REPORT));
    REPORT->magic = REPORT_MAGIC;
    REPORT->count = B->test_count;
    REPORT->bench_count = B->bench_count;
}

static const char *verdict(void)
{
    return spk_verdict((const uint8_t *)REPORT->results, B->test_count);
}

static void print_result(void)
{
    unsigned pass = 0, fail = 0, skip = 0;
    for (unsigned i = 0; i < B->test_count; ++i) {
        const uint8_t r = REPORT->results[i];
        if (r == SPK_PASS) pass++;
        else if (r == SPK_SKIP) skip++;
        else fail++;
    }
    spk_printf("HWTEST RESULT: %s (%u passed, %u failed, %u skipped)\r\n", verdict(), pass, fail, skip);
}

/* ------------------------------------------------------------------ faults */

void spk_fault_report(const uint32_t *frame)
{
    char line[160];
    const uint32_t i = s_board != NULL ? REPORT->current : 0xFFFFFFFFu;
    const char *name = "?", *kind = "test";
    if (s_board != NULL && i < B->test_count) {
        name = B->tests[i].name;
    } else if (s_board != NULL && i >= B->test_count && i < B->test_count + B->bench_count) {
        name = B->benches[i - B->test_count].name;
        kind = "benchmark";
    }
    const int n = snprintf(line, sizeof(line),
                           "\r\n  FAIL  CPU fault in %s '%s': PC 0x%08lX, CFSR 0x%08lX, BFAR 0x%08lX; resetting\r\n", kind,
                           name, (unsigned long)frame[6], (unsigned long)SPK_SCB_CFSR, (unsigned long)SPK_SCB_BFAR);
    if (s_board != NULL && n > 0) {
        void (*out)(const char *, size_t) = OPS->fault_write != NULL ? OPS->fault_write : OPS->write;
        out(line, (size_t)n);
    }
    for (;;) {
    }
}

#if defined(__arm__) && !defined(SPARKCORE_HOST_TEST)
__attribute__((naked)) void spk_hardfault_handler(void)
{
    __asm volatile("tst lr, #4\n ite eq\n mrseq r0, msp\n mrsne r0, psp\n b spk_fault_report\n");
}
#else
void spk_hardfault_handler(void)
{
}
#endif

/* ------------------------------------------------------------------ runner */

/* Tests that passed since this boot: plain RAM (cleared at every reset, not
 * .noinit), so after a watchdog reset a benchmark does not use hardware that
 * a test set up before the reset. */
static uint32_t s_ran_this_boot;

static int test_index(const char *name, size_t len)
{
    for (unsigned i = 0; i < B->test_count; ++i)
        if (strlen(B->tests[i].name) == len && strncmp(B->tests[i].name, name, len) == 0) return (int)i;
    return -1;
}

static bool in_image(const char *name, size_t len)
{
    return test_index(name, len) >= 0;
}

static bool ran_this_boot(const char *name, size_t len)
{
    const int i = test_index(name, len);
    return i >= 0 && i < 32 && (s_ran_this_boot & (1u << i)) != 0u;
}

bool spk_test_in_image(const char *name)
{
    return in_image(name, strlen(name));
}

bool spk_test_ran(const char *name)
{
    return ran_this_boot(name, strlen(name));
}

/* NULL when every test the benchmark needs passed in this boot, else the
 * first one that did not (*in: whether it is in the image at all). */
static const char *missing_test(const char *requires, char *out, size_t cap, bool *in)
{
    for (const char *p = requires; p != NULL && *p != '\0';) {
        while (*p == ' ' || *p == ',') ++p;
        const char *end = p;
        while (*end != '\0' && *end != ' ' && *end != ',') ++end;
        if (end > p && !ran_this_boot(p, (size_t)(end - p))) {
            *in = in_image(p, (size_t)(end - p));
            const size_t n = (size_t)(end - p) < cap - 1u ? (size_t)(end - p) : cap - 1u;
            memcpy(out, p, n);
            out[n] = '\0';
            return out;
        }
        p = end;
    }
    return NULL;
}

static void run_benches(unsigned first)
{
    if (B->bench_count == 0u) return;
    if (first == 0u) {
        const int blocker = spk_bench_blocker((const uint8_t *)REPORT->results, B->test_count);
        if (blocker >= 0) {
            const uint8_t r = REPORT->results[blocker];
            spk_printf("\r\nHWTEST BENCH SKIPPED: test '%s' %s; benchmarks run only when every test passed\r\n",
                       B->tests[blocker].name, r == SPK_SKIP ? "was skipped" : r == SPK_NOT_RUN ? "did not run" : "failed");
            for (unsigned b = 0; b < B->bench_count && b < SPK_MAX_BENCHES; ++b) REPORT->bench_results[b] = SPK_SKIP;
            flush();
            return;
        }
        spk_printf("\r\nHWTEST BENCH START: %u benchmark(s):", B->bench_count);
        for (unsigned b = 0; b < B->bench_count; ++b) spk_printf(" %s", B->benches[b].name);
        spk_printf("\r\n");
    }
    for (unsigned b = first; b < B->bench_count && b < SPK_MAX_BENCHES; ++b) {
        const spk_bench_t *bench = &B->benches[b];
        REPORT->current = B->test_count + b;
        REPORT->bench_results[b] = SPK_RUNNING;
        flush();
        s_failed = false;
        s_skipped = false;
        if (OPS->status != NULL) OPS->status(SPK_STATUS_RUNNING);
        spk_printf("\r\n[bench %s] %s\r\n", bench->name, bench->what);
        const uint32_t start = OPS->millis();
        char missing[24];
        bool in = false;
        if (missing_test(bench->requires, missing, sizeof(missing), &in) != NULL) {
            if (in)
                spk_skip("needs test '%s' to have passed since this boot (it sets the hardware up); "
                         "it ran before a reset", missing);
            else
                spk_skip("needs test '%s' in the same run (it sets the hardware up)", missing);
        } else
            bench->run();
        const uint8_t result = s_failed ? SPK_FAIL : s_skipped ? SPK_SKIP : SPK_PASS;
        REPORT->bench_results[b] = result;
        flush();
        spk_printf("[bench %s] %s (%lu ms)\r\n", bench->name,
                   result == SPK_PASS ? "DONE" : result == SPK_SKIP ? "SKIP" : "FAIL", (unsigned long)(OPS->millis() - start));
    }
    spk_printf("HWTEST BENCH END\r\n");
}

void spk_run(const spk_board_t *board)
{
    s_board = board;
    const unsigned count = B->test_count, benches = B->bench_count;
    const bool resumed = OPS->reset_by_watchdog != NULL && OPS->reset_by_watchdog() && REPORT->magic == REPORT_MAGIC &&
                         REPORT->count == count && REPORT->bench_count == benches && REPORT->done == 0u &&
                         REPORT->current < count + benches;
    unsigned first = 0u, first_bench = 0u;
    if (OPS->link_init != NULL) OPS->link_init(resumed);
    if (resumed && REPORT->current < count) {
        first = REPORT->current + 1u;
        const uint32_t khz = REPORT->sweep_khz, headroom = REPORT->headroom_result;
        spk_printf("\r\nHWTEST RESUME: test '%s' hung and the watchdog reset the board\r\n", B->tests[first - 1u].name);
        if (khz != 0u) spk_info("it was trying " SPK_MHZ_FMT, SPK_MHZ(khz));
        if (headroom != 0u)
            spk_info("the firmware can run it slower, so this is its limit and not a fault; "
                     "the steps after it were not run");
        report_set(REPORT->current, headroom != 0u ? (uint8_t)headroom : (uint8_t)SPK_HUNG);
        spk_sweep_step(0u, false);
    } else if (resumed) {
        first = count;
        first_bench = REPORT->current - count + 1u;
        spk_printf("\r\nHWTEST BENCH HUNG: benchmark '%s' hung and the watchdog reset the board\r\n",
                   B->benches[first_bench - 1u].name);
        REPORT->bench_results[first_bench - 1u] = SPK_HUNG;
        flush();
    } else {
        report_reset();
        spk_printf("\r\n\r\nHWTEST START: %s hardware test, %u test(s):", B->name, count);
        for (unsigned i = 0; i < count; ++i) spk_printf(" %s", B->tests[i].name);
        spk_printf("\r\n");
        spk_printf("HWTEST BOARD: board=%s; firmware=%s; sparkcore=%s; benchmarks=%u\r\n", B->name,
                   B->firmware != NULL ? B->firmware : "unknown", SPARKCORE_VERSION, benches);
    }
    if (OPS->before_tests != NULL) OPS->before_tests(resumed);
    if (OPS->watchdog_start != NULL) OPS->watchdog_start();
    if (OPS->start != NULL) OPS->start();

    for (unsigned i = first; i < count; ++i) {
        report_set(i, SPK_RUNNING);
        s_failed = false;
        s_skipped = false;
        spk_sweep_step(0u, false);
        if (OPS->status != NULL) OPS->status(SPK_STATUS_RUNNING);
        spk_printf("\r\n[%s] %s\r\n", B->tests[i].name, B->tests[i].what);
        const uint32_t start = OPS->millis();
        B->tests[i].run();
        const uint8_t result = s_failed ? SPK_FAIL : s_skipped ? SPK_SKIP : SPK_PASS;
        report_set(i, result);
        if (result == SPK_PASS && i < 32u) s_ran_this_boot |= 1u << i;
        spk_printf("[%s] %s (%lu ms)\r\n", B->tests[i].name, spk_result_name(result),
                   (unsigned long)(OPS->millis() - start));
    }
    run_benches(first_bench);

    REPORT->done = 1u;
    report_set(count + benches, SPK_NOT_RUN);
    spk_printf("\r\n");
    for (unsigned i = 0; i < count; ++i) {
        spk_printf("  %-8s %s", B->tests[i].name, spk_result_name(REPORT->results[i]));
        const uint32_t khz = REPORT->passed_khz[i];
        if (khz != 0u) spk_printf(", passed up to " SPK_MHZ_FMT, SPK_MHZ(khz));
        spk_printf("\r\n");
    }
    print_result();

    const char *v = verdict();
    if (OPS->status != NULL)
        OPS->status(v[0] == 'F' ? SPK_STATUS_FAIL : v[0] == 'P' ? SPK_STATUS_PASS : SPK_STATUS_INCOMPLETE);
    if (OPS->after_tests != NULL) OPS->after_tests(v);
    spk_printf("Press r to run again.\r\n");

    /* Final loop: live tests, the result every 10 s for late terminals. */
    uint32_t last = OPS->millis();
    for (;;) {
        spk_alive();
        if (OPS->idle != NULL) OPS->idle();
        for (unsigned i = 0; i < count; ++i)
            if (B->tests[i].live != NULL && REPORT->results[i] != SPK_HUNG) B->tests[i].live();
        if (OPS->millis() - last >= 10000u) {
            last += 10000u;
            print_result();
        }
        const int key = OPS->read_key != NULL ? OPS->read_key() : -1;
        if ((key == 'r' || key == 'R') && OPS->system_reset != NULL) OPS->system_reset();
    }
}
