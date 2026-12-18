/* "math": float FIR, biquad, 256-point FFT, Q15 dot product. */
#include "sparkcore/bench.h"

#include <math.h>
#include <string.h>

#define N 256u
#define TAPS 32u

static float s_in[N + TAPS], s_out[N + TAPS], s_coeffs[TAPS], s_re[N], s_im[N], s_tw[N];
static int16_t s_qa[N], s_qb[N];
static volatile int64_t s_sink;

static void fir(void *ctx)
{
    (void)ctx;
    spk_fir_f32(s_coeffs, TAPS, s_in, s_out, N + TAPS - 1u);
}

static void biquad(void *ctx)
{
    (void)ctx;
    static const float c[5] = {0.0675f, 0.1349f, 0.0675f, -1.1430f, 0.4128f};
    float state[2] = {0.0f, 0.0f};
    spk_biquad_f32(c, state, s_in, s_out, N);
}

static void fft(void *ctx)
{
    (void)ctx;
    for (unsigned i = 0; i < N; ++i) {
        s_re[i] = s_in[i];
        s_im[i] = 0.0f;
    }
    spk_fft_f32(s_re, s_im, s_tw, N);
}

static void dot(void *ctx)
{
    (void)ctx;
    s_sink = spk_dot_q15(s_qa, s_qb, N);
}

void spk_bench_math(void)
{
    for (unsigned i = 0; i < N + TAPS; ++i) s_in[i] = (float)cos(6.283185307179586 * 8.0 * i / N);
    for (unsigned i = 0; i < TAPS; ++i) s_coeffs[i] = 1.0f / TAPS;
    for (unsigned i = 0; i < N; ++i) {
        s_qa[i] = (int16_t)(i * 97u);
        s_qb[i] = (int16_t)(32767 - (int)i * 61);
    }
    spk_fft_twiddles(s_tw, N);

    spk_doing("FFT check: a cosine at bin 8");
    fft(NULL);
    float peak = 0.0f;
    unsigned at = 0;
    for (unsigned i = 0; i < N / 2u; ++i) {
        const float m = s_re[i] * s_re[i] + s_im[i] * s_im[i];
        if (m > peak) {
            peak = m;
            at = i;
        }
    }
    spk_check(at == 8u && fabsf(sqrtf(peak) - N / 2.0f) < 0.5f, "FFT finds the cosine at bin %u (expected 8)", at);

    spk_timing_t t = spk_bench_time(fir, NULL, 300u);
    spk_bench_result("fir32-f32", spk_rate_milli((uint64_t)TAPS * N * t.runs, t.cycles, spk_board()->ops->cpu_hz()) / 1000000,
                     "MMAC/s");
    t = spk_bench_time(biquad, NULL, 300u);
    spk_bench_result("biquad-f32", spk_rate_milli((uint64_t)N * t.runs, t.cycles, spk_board()->ops->cpu_hz()) / 1000000,
                     "Msample/s");
    t = spk_bench_time(fft, NULL, 300u);
    spk_bench_result("fft256-f32", spk_bench_ns(t) / 1000, "us");
    t = spk_bench_time(dot, NULL, 300u);
    spk_bench_result("dot-q15", spk_rate_milli((uint64_t)N * t.runs, t.cycles, spk_board()->ops->cpu_hz()) / 1000000,
                     "MMAC/s");
}
