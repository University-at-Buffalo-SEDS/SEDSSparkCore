#include "sparkcore/pure.h"

#include <string.h>

uint32_t spk_pattern(uint32_t addr)
{
    uint32_t x = addr * 0x9E3779B1u; /* odd multiplier and xorshift: both invertible */
    x ^= x >> 15;
    return x * 0x85EBCA77u;
}

void spk_fault_note(spk_fault_t *f, uint32_t addr, uint32_t expected, uint32_t got)
{
    if (f->errors == 0u) {
        f->first_addr = addr;
        f->first_expected = expected;
        f->first_got = got;
    }
    if (f->errors != UINT32_MAX) f->errors++;
    f->bad_bits |= expected ^ got;
}

uint8_t spk_fault_dq_lines(const spk_fault_t *f)
{
    const uint32_t b = f->bad_bits;
    return (uint8_t)(b | (b >> 8) | (b >> 16) | (b >> 24));
}

bool spk_rates_rising(const uint32_t *rates, size_t count, uint32_t max_rate)
{
    if (count == 0u) return false;
    for (size_t i = 1; i < count; ++i)
        if (rates[i] <= rates[i - 1u]) return false;
    return max_rate == 0u || rates[count - 1u] == max_rate;
}

uint8_t spk_breath(uint32_t ms, uint32_t period_ms)
{
    const uint32_t half = period_ms / 2u;
    if (half == 0u) return 0u;
    const uint32_t t = ms % period_ms;
    uint32_t x = (t < half ? t : period_ms - t) * 256u / half; /* 0..256 triangle */
    if (x > 256u) x = 256u;
    return (uint8_t)(x * x * SPK_LED_FULL / 65536u);
}

static void fill(uint8_t *duty, unsigned count, uint8_t r, uint8_t g, uint8_t b)
{
    for (unsigned i = 0; i + 2u < count; i += 3u) {
        duty[i] = r;
        duty[i + 1u] = g;
        duty[i + 2u] = b;
    }
}

static const struct {
    const char *name;
    uint8_t rgb; /* bit 0 red, bit 1 green, bit 2 blue */
} s_colours[SPK_COLOUR_COUNT] = {{"red", 1u},  {"yellow", 3u},  {"green", 2u}, {"cyan", 6u},
                                 {"blue", 4u}, {"magenta", 5u}, {"white", 7u}};

const char *spk_colour_name(unsigned colour)
{
    return s_colours[colour % SPK_COLOUR_COUNT].name;
}

void spk_colour(unsigned colour, uint8_t level, uint8_t *duty, unsigned count)
{
    const uint8_t rgb = s_colours[colour % SPK_COLOUR_COUNT].rgb;
    fill(duty, count, (rgb & 1u) != 0u ? level : 0u, (rgb & 2u) != 0u ? level : 0u, (rgb & 4u) != 0u ? level : 0u);
}

void spk_unicorn(uint32_t ms, uint8_t *duty, unsigned count)
{
    const uint32_t turn = 6u * 256u; /* six ramps: red-yellow-green-cyan-blue-magenta-red */
    const uint32_t hue = (ms % SPK_UNICORN_MS) * turn / SPK_UNICORN_MS;
    uint8_t rgb[3];
    for (unsigned i = 0; i < 3u; ++i) {
        uint32_t d = (hue + turn - i * turn / 3u) % turn; /* from this channel's own colour */
        if (d > turn / 2u) d = turn - d;
        const uint32_t x = d <= 256u ? 256u : d < 512u ? 512u - d : 0u;
        rgb[i] = (uint8_t)(x * x * SPK_LED_FULL / 65536u); /* squared so it looks even */
    }
    fill(duty, count, rgb[0], rgb[1], rgb[2]);
}

void spk_random_colour(uint32_t random, uint8_t rgb[3])
{
    uint32_t top = 0u, low = 255u;
    for (unsigned i = 0; i < 3u; ++i) {
        rgb[i] = (uint8_t)(random >> (8u * i));
        if (rgb[i] > top) top = rgb[i];
        if (rgb[i] < low) low = rgb[i];
    }
    for (unsigned i = 0; i < 3u; ++i)
        rgb[i] = (uint8_t)(top != low ? (rgb[i] - low) * SPK_LED_FULL / (top - low) : SPK_LED_FULL);
}

void spk_led_effect(spk_led_mode_t mode, uint32_t ms, uint8_t *duty, unsigned count)
{
    const uint8_t b = spk_breath(ms, SPK_BREATH_MS);
    switch (mode) {
    case SPK_LED_RUNNING: fill(duty, count, 0u, 0u, b); break;
    case SPK_LED_PASS: fill(duty, count, 0u, b, 0u); break;
    case SPK_LED_FAIL: fill(duty, count, (ms / 125u) % 2u ? 0u : SPK_LED_FULL, 0u, 0u); break;
    case SPK_LED_INCOMPLETE: fill(duty, count, b, (uint8_t)(b / 3u), 0u); break;
    case SPK_LED_UNICORN: spk_unicorn(ms, duty, count); break;
    case SPK_LED_MANUAL:
    default: break;
    }
}

const char *spk_result_name(uint8_t result)
{
    switch (result) {
    case SPK_PASS: return "PASS";
    case SPK_FAIL: return "FAIL";
    case SPK_SKIP: return "SKIP";
    case SPK_HUNG: return "FAIL (hung, watchdog reset)";
    case SPK_RUNNING: return "RUNNING";
    default: return "NOT RUN";
    }
}

const char *spk_verdict(const uint8_t *results, size_t count)
{
    bool incomplete = count == 0u;
    for (size_t i = 0; i < count; ++i) {
        if (results[i] == SPK_FAIL || results[i] == SPK_HUNG) return "FAIL";
        if (results[i] != SPK_PASS) incomplete = true;
    }
    return incomplete ? "INCOMPLETE" : "PASS";
}

int spk_bench_blocker(const uint8_t *results, size_t count)
{
    /* A failure is named before a skip: it is the reason that matters more. */
    for (size_t i = 0; i < count; ++i)
        if (results[i] == SPK_FAIL || results[i] == SPK_HUNG) return (int)i;
    for (size_t i = 0; i < count; ++i)
        if (results[i] != SPK_PASS) return (int)i;
    return -1;
}

void spk_milli_text(int64_t milli, char out[24])
{
    char digits[24];
    size_t n = 0;
    const bool negative = milli < 0;
    uint64_t v = negative ? (uint64_t)(-(milli + 1)) + 1u : (uint64_t)milli;
    for (unsigned i = 0; i < 3u; ++i) {
        digits[n++] = (char)('0' + v % 10u);
        v /= 10u;
    }
    digits[n++] = '.';
    do {
        digits[n++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v != 0u && n < sizeof(digits) - 1u);
    size_t at = 0;
    if (negative) out[at++] = '-';
    while (n != 0u && at < 23u) out[at++] = digits[--n];
    out[at] = '\0';
}

int64_t spk_rate_milli(uint64_t amount, uint64_t cycles, uint32_t hz)
{
    if (cycles == 0u || hz == 0u) return 0;
    uint64_t scale = 1u; /* amount * hz must fit: drop precision of very large amounts */
    while (amount > UINT64_MAX / hz) {
        amount /= 2u;
        scale *= 2u;
    }
    const uint64_t product = amount * hz;
    const uint64_t whole = product / cycles, rest = product % cycles;
    const uint64_t frac = rest <= UINT64_MAX / 1000u ? rest * 1000u / cycles : rest / (cycles / 1000u + 1u);
    if (whole > (uint64_t)INT64_MAX / 1000u / scale) return INT64_MAX;
    return (int64_t)((whole * 1000u + frac) * scale);
}
