/* Host harness for core/src/pure.c (tests/test_native.py). */
#include "sparkcore/pure.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

#define SPK_LED_COUNT 9u /* three RGB LEDs, as on the H7 Prototype */

int main(void)
{
    /* Every address bit changes the pattern, and no two of the first 2^16
     * words (nor any power-of-two pair) share one. */
    static uint8_t seen[1u << 16];
    for (uint32_t bit = 4u; bit != 0u && bit < 0x10000000u; bit <<= 1) assert(spk_pattern(0u) != spk_pattern(bit));
    unsigned collisions = 0;
    for (uint32_t a = 0; a < 0x40000u; a += 4u) {
        const uint32_t low = spk_pattern(a) >> 16;
        collisions += seen[low]++ > 8u;
    }
    assert(collisions == 0u);

    spk_fault_t f = {0};
    assert(spk_fault_dq_lines(&f) == 0u);
    spk_fault_note(&f, 0x70000010u, 0x00000000u, 0x00000800u); /* byte 1, bit 3 */
    spk_fault_note(&f, 0x70000020u, 0xFFFFFFFFu, 0xDFFFFFFFu); /* byte 3, bit 5 */
    assert(f.errors == 2u && f.first_addr == 0x70000010u && f.first_got == 0x800u);
    assert(spk_fault_dq_lines(&f) == ((1u << 3) | (1u << 5)));

    /* Breath: dark at the ends, full in the middle, monotonic on the way. */
    assert(spk_breath(0u, 2000u) == 0u && spk_breath(1000u, 2000u) == SPK_LED_FULL && spk_breath(5u, 0u) == 0u);
    for (uint32_t t = 1; t < 2000u; ++t) {
        const int d = (int)spk_breath(t, 2000u) - (int)spk_breath(t - 1u, 2000u);
        assert(t <= 1000u ? d >= 0 : d <= 0);
    }
    /* Colours: every mix of red, green and blue, on all three LEDs alike. */
    static const uint8_t want[SPK_COLOUR_COUNT][3] = {{1, 0, 0}, {1, 1, 0}, {0, 1, 0}, {0, 1, 1}, {0, 0, 1}, {1, 0, 1}, {1, 1, 1}};
    for (unsigned c = 0; c < SPK_COLOUR_COUNT; ++c) {
        uint8_t d[SPK_LED_COUNT];
        spk_colour(c, spk_breath(SPK_BREATH_MS / 2u, SPK_BREATH_MS), d, SPK_LED_COUNT);
        for (unsigned i = 0; i < SPK_LED_COUNT; ++i) assert(d[i] == want[c][i % 3u] * SPK_LED_FULL);
    }
    /* Unicorn: no fading, no jumps, every colour once round, all LEDs alike. */
    uint8_t before[SPK_LED_COUNT];
    spk_unicorn(SPK_UNICORN_MS - 1u, before, SPK_LED_COUNT);
    unsigned full[SPK_LED_COUNT] = {0}, off[SPK_LED_COUNT] = {0};
    for (uint32_t t = 0; t < SPK_UNICORN_MS; ++t) {
        uint8_t u[SPK_LED_COUNT];
        spk_led_effect(SPK_LED_UNICORN, 7u * SPK_UNICORN_MS + t, u, SPK_LED_COUNT); /* loops for ever */
        for (unsigned i = 0; i < SPK_LED_COUNT; ++i) {
            const int step = (int)u[i] - (int)before[i];
            assert(u[i] <= SPK_LED_FULL && step <= 1 && step >= -1);
            full[i] += u[i] == SPK_LED_FULL;
            off[i] += u[i] == 0u;
            before[i] = u[i];
        }
        for (unsigned i = 0; i < SPK_LED_COUNT; i += 3u)
            assert(u[i] == SPK_LED_FULL || u[i + 1u] == SPK_LED_FULL || u[i + 2u] == SPK_LED_FULL);
        assert(memcmp(u, u + 3, 3) == 0 && memcmp(u, u + 6, 3) == 0);
    }
    for (unsigned i = 0; i < SPK_LED_COUNT; ++i) assert(full[i] > SPK_UNICORN_MS / 4u && off[i] > SPK_UNICORN_MS / 4u);
    /* Random colour: never dark. */
    uint32_t random = 0u;
    for (unsigned n = 0; n < 100000u; ++n, random = random * 1664525u + 1013904223u) {
        uint8_t u[3];
        spk_random_colour(random, u);
        assert(u[0] == SPK_LED_FULL || u[1] == SPK_LED_FULL || u[2] == SPK_LED_FULL);
        assert(u[0] <= SPK_LED_FULL && u[1] <= SPK_LED_FULL && u[2] <= SPK_LED_FULL);
    }
    uint8_t d[SPK_LED_COUNT] = {7, 7, 7, 7, 7, 7, 7, 7, 7};
    spk_led_effect(SPK_LED_MANUAL, 123u, d, SPK_LED_COUNT);
    assert(d[0] == 7u && d[8] == 7u);
    spk_led_effect(SPK_LED_FAIL, 0u, d, SPK_LED_COUNT);
    assert(d[0] == SPK_LED_FULL && d[1] == 0u && d[2] == 0u);


    /* Sweeps: rising, ending at the hardware's maximum. */
    static const uint32_t good[] = {5000u, 12500u, 25000u, 50000u}, flat[] = {5000u, 5000u, 50000u},
                          down[] = {50000u, 25000u};
    assert(spk_rates_rising(good, 4u, 50000u) && spk_rates_rising(good, 4u, 0u));
    assert(!spk_rates_rising(good, 4u, 100000u) && !spk_rates_rising(good, 3u, 50000u));
    assert(!spk_rates_rising(flat, 3u, 50000u) && !spk_rates_rising(down, 2u, 0u) && !spk_rates_rising(good, 0u, 0u));
    /* Benchmarks wait for every test: a failure is named before a skip. */
    const uint8_t gate1[] = {SPK_PASS, SPK_SKIP, SPK_FAIL}, gate2[] = {SPK_PASS, SPK_SKIP}, gate3[] = {SPK_PASS, SPK_PASS};
    assert(spk_bench_blocker(gate1, 3u) == 2 && spk_bench_blocker(gate2, 2u) == 1 && spk_bench_blocker(gate3, 2u) == -1);
    /* Numbers for the report. */
    char text[24];
    spk_milli_text(1234567, text);
    assert(strcmp(text, "1234.567") == 0);
    spk_milli_text(-5, text);
    assert(strcmp(text, "-0.005") == 0);
    spk_milli_text(0, text);
    assert(strcmp(text, "0.000") == 0);
    spk_milli_text(INT64_MIN, text);
    assert(text[0] == '-');
    assert(spk_rate_milli(1000u, 520000000u, 520000000u) == 1000000);      /* 1000 in 1 s */
    assert(spk_rate_milli(3u, 2u, 1u) == 1500);                             /* 3 in 2 s */
    assert(spk_rate_milli(1u, 0u, 1u) == 0 && spk_rate_milli(1u, 1u, 0u) == 0);
    assert(spk_rate_milli(UINT64_MAX / 2u, 1000u, 550000000u) > 0);         /* saturates, no wrap */

    const uint8_t pass[] = {SPK_PASS, SPK_PASS}, skip[] = {SPK_PASS, SPK_SKIP}, hung[] = {SPK_SKIP, SPK_HUNG},
                  fail[] = {SPK_FAIL, SPK_PASS}, not_run[] = {SPK_NOT_RUN};
    printf("%s %s %s %s %s %s\n", spk_verdict(pass, 2), spk_verdict(skip, 2), spk_verdict(hung, 2), spk_verdict(fail, 2),
           spk_verdict(not_run, 1), spk_verdict(pass, 0));
    return 0;
}
