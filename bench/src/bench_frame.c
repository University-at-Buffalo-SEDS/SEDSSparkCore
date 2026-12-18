/* "frame": the board's frame codec (SEDSnet in the application images), encode
 * and decode of a 64-byte payload. */
#include "sparkcore/bench.h"

#include <string.h>

static const spk_bench_port_t *s_p;
static uint8_t s_payload[64], s_frame[256], s_back[64];
static size_t s_len;
static bool s_ok;

static void encode(void *ctx)
{
    (void)ctx;
    s_ok = s_p->frame_encode(s_payload, sizeof(s_payload), s_frame, sizeof(s_frame)) == s_len && s_ok;
}

static void decode(void *ctx)
{
    (void)ctx;
    s_ok = s_p->frame_decode(s_frame, s_len, s_back, sizeof(s_back)) == sizeof(s_payload) && s_ok;
}

void spk_bench_frame(void)
{
    s_p = spk_board()->bench_port;
    if (s_p == NULL || s_p->frame_encode == NULL || s_p->frame_decode == NULL) {
        spk_skip("the board has no frame codec hook (hardware test images usually do not link SEDSnet)");
        return;
    }
    const char *name = s_p->frame_name != NULL ? s_p->frame_name : "frame";
    for (unsigned i = 0; i < sizeof(s_payload); ++i) s_payload[i] = (uint8_t)(i * 29u + 11u);
    s_len = s_p->frame_encode(s_payload, sizeof(s_payload), s_frame, sizeof(s_frame));
    const size_t back = s_len != 0u ? s_p->frame_decode(s_frame, s_len, s_back, sizeof(s_back)) : 0u;
    if (!spk_check(back == sizeof(s_payload) && memcmp(s_back, s_payload, sizeof(s_payload)) == 0,
                   "%s: a 64-byte payload comes back from its frame (%lu bytes)", name, (unsigned long)s_len))
        return;
    s_ok = true;
    spk_timing_t t = spk_bench_time(encode, NULL, 200u);
    spk_bench_result("encode", spk_bench_ns(t) / 1000, "us");
    t = spk_bench_time(decode, NULL, 200u);
    spk_bench_result("decode", spk_bench_ns(t) / 1000, "us");
    spk_check(s_ok, "%s: every frame right while measuring", name);
}
