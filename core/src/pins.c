/* GPIO shorts and transceiver echo. */
#include "sparkcore/modules.h"

bool spk_pins_shorts(const spk_pin_ops_t *ops, const spk_pin_t *pins, unsigned count)
{
    unsigned stuck = 0, shorts = 0;
    spk_doing("pulling every pin up, then down");
    for (unsigned pass = 0; pass < 2u; ++pass) {
        const bool up = pass == 0u;
        for (unsigned i = 0; i < count; ++i) ops->mode(&pins[i], up ? SPK_PIN_PULL_UP : SPK_PIN_PULL_DOWN);
        spk_delay_ms(2u);
        for (unsigned i = 0; i < count; ++i) {
            if (ops->high(&pins[i]) == up) continue;
            stuck++;
            spk_check(false, "%s stays %s: shorted to %s?", pins[i].label, up ? "low" : "high", up ? "GND" : "3V3");
        }
    }
    spk_doing("driving each pin low and watching the others");
    for (unsigned i = 0; i < count; ++i) ops->mode(&pins[i], SPK_PIN_PULL_UP);
    for (unsigned i = 0; i < count; ++i) {
        ops->mode(&pins[i], SPK_PIN_OPEN_DRAIN_LOW);
        spk_delay_ms(1u);
        for (unsigned k = i + 1u; k < count; ++k) {
            if (ops->high(&pins[k])) continue;
            ops->mode(&pins[i], SPK_PIN_PULL_UP);
            spk_delay_ms(1u);
            const bool follows = ops->high(&pins[k]); /* not simply stuck low */
            ops->mode(&pins[i], SPK_PIN_OPEN_DRAIN_LOW);
            spk_delay_ms(1u);
            if (!follows) continue;
            shorts++;
            spk_check(false, "%s and %s are shorted together", pins[i].label, pins[k].label);
        }
        ops->mode(&pins[i], SPK_PIN_PULL_UP);
    }
    for (unsigned i = 0; i < count; ++i) ops->mode(&pins[i], SPK_PIN_ANALOG);
    return spk_check(stuck == 0u && shorts == 0u, "%u GPIOs: %u stuck, %u shorted pairs", count, stuck, shorts);
}

spk_echo_result_t spk_echo(const spk_echo_t *e)
{
    spk_echo_result_t r = {0, 0};
    e->drive(true);
    for (unsigned i = 0; i < e->pulses; ++i) {
        spk_delay_us(e->gap_us);
        r.recessive_ok += e->sense();
        e->drive(false);
        spk_delay_us(e->low_us);
        r.dominant_ok += !e->sense();
        e->drive(true);
    }
    return r;
}
