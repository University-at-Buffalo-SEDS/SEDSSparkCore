/* UART loop-back through a jumper, slowest to fastest. */
#include "sparkcore/modules.h"

static spk_step_t uart_step(void *ctx, unsigned s)
{
    const spk_uart_loop_t *u = ctx;
    const uint32_t baud = u->bauds[s];
    spk_doing("%lu baud: sending 256 bytes", (unsigned long)baud);
    const bool ok = u->setup(baud);
    if (ok) u->flush();
    /* Eight at a time: back to back on the wire, and they fit a FIFO. */
    unsigned good = 0;
    for (unsigned i = 0; ok && i < 256u; i += 8u) {
        uint8_t out[8], in[8];
        for (unsigned k = 0; k < 8u; ++k) {
            out[k] = (uint8_t)((i + k) * 167u + 13u);
            in[k] = (uint8_t)~out[k];
        }
        u->transfer8(out, in);
        for (unsigned k = 0; k < 8u; ++k) good += in[k] == out[k];
    }
    return spk_check(good == 256u, "%u of 256 bytes came back at %lu baud%s", good, (unsigned long)baud,
                     good == 0u && s == 0u ? " (is the jumper fitted?)" : "")
               ? SPK_STEP_PASS
               : SPK_STEP_FAIL;
}

bool spk_uart_loop(const spk_uart_loop_t *u)
{
    const spk_sweep_t sweep = {.what = u->name, .rates = u->bauds, .count = u->count, .max_rate = u->max_baud,
                               .must_pass = u->count, .khz = false, .step = uart_step, .ctx = (void *)u};
    return spk_sweep(&sweep) == u->count;
}
