/* LED blink and light show, on top of the board's LED driver. */
#include "sparkcore/modules.h"

void spk_leds_blink(const spk_leds_t *leds, uint32_t blink_ms)
{
    spk_info("watch the LEDs: each colour blinks once, in this order");
    for (unsigned i = 0; i < leds->count && i < SPK_LED_MAX; ++i) {
        uint8_t duty[SPK_LED_MAX] = {0};
        duty[i] = SPK_LED_FULL;
        leds->set(duty);
        spk_doing("blink: %s", leds->names[i]);
        spk_delay_ms(blink_ms);
        duty[i] = 0u;
        leds->set(duty);
        spk_delay_ms(blink_ms);
    }
}

void spk_leds_show(const spk_leds_t *leds, unsigned unicorn_laps, uint32_t random_ms, uint32_t random_step_ms)
{
    const unsigned n = leds->count < SPK_LED_MAX ? leds->count : SPK_LED_MAX;
    spk_info("all LEDs together, fading up and down through every colour");
    for (unsigned colour = 0; colour < SPK_COLOUR_COUNT; ++colour) {
        spk_doing("breathing: %s", spk_colour_name(colour));
        const uint32_t start = spk_millis();
        for (uint32_t ms = 0; ms < SPK_BREATH_MS; ms = spk_millis() - start) {
            uint8_t duty[SPK_LED_MAX];
            spk_colour(colour, spk_breath(ms, SPK_BREATH_MS), duty, n);
            leds->set(duty);
            spk_delay_ms(4u);
        }
    }

    spk_info("unicorn vomit: all LEDs drift together through the whole colour wheel");
    for (unsigned lap = 1; lap <= unicorn_laps; ++lap) {
        spk_doing("unicorn vomit, lap %u of %u", lap, unicorn_laps);
        const uint32_t start = spk_millis();
        for (uint32_t ms = 0; ms < SPK_UNICORN_MS; ms = spk_millis() - start) {
            uint8_t duty[SPK_LED_MAX];
            spk_unicorn(ms, duty, n);
            leds->set(duty);
            spk_alive();
            spk_delay_ms(4u);
        }
    }

    if (leds->random == NULL) {
        spk_info("no random colours: the board has no RNG hook");
        return;
    }
    spk_info("chaos: a new random colour on each LED every %u ms, for %u s", (unsigned)random_step_ms,
             (unsigned)(random_ms / 1000u));
    bool ok = true;
    const uint32_t begin = spk_millis();
    for (uint32_t next = 0; ok && next < random_ms; next += random_step_ms) {
        if (next % 5000u == 0u) spk_doing("chaos, %u s left", (unsigned)(random_ms - next) / 1000u);
        uint8_t duty[SPK_LED_MAX];
        for (unsigned led = 0; led < n / 3u; ++led) {
            uint32_t random = 0u;
            ok = ok && leds->random(&random);
            spk_random_colour(random, &duty[3u * led]);
        }
        leds->set(duty);
        spk_alive();
        while (spk_millis() - begin < next + random_step_ms) {
        }
    }
    spk_check(ok, "RNG picked every colour");
}
