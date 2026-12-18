/* The generic sweep: slowest step first, up to the most the hardware supports. */
#include "sparkcore/sparkcore.h"

unsigned spk_sweep(const spk_sweep_t *s)
{
    if (!spk_rates_rising(s->rates, s->count, s->max_rate)) {
        spk_check(false, "%s: the steps must rise from the slowest to %lu, the most the hardware supports", s->what,
                  (unsigned long)s->max_rate);
        return 0u;
    }
    unsigned passed = 0u;
    for (unsigned i = 0; i < s->count; ++i) {
        if (s->khz) spk_sweep_step(s->rates[i], i >= s->must_pass);
        const spk_step_t r = s->step(s->ctx, i);
        if (r != SPK_STEP_PASS) break;
        passed++;
        if (s->khz) spk_sweep_passed(s->rates[i]);
    }
    if (s->khz) spk_sweep_step(0u, false);
    return passed;
}
