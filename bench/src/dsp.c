/* Float and fixed-point DSP kernels for the math benchmark, written for
 * SparkCore (plain C, no CMSIS-DSP), host tested for their results. */
#include "sparkcore/bench.h"

#include <math.h>

void spk_fir_f32(const float *coeffs, unsigned taps, const float *in, float *out, unsigned n)
{
    for (unsigned i = 0; i + taps <= n; ++i) {
        float acc = 0.0f;
        for (unsigned k = 0; k < taps; ++k) acc += coeffs[k] * in[i + k];
        out[i] = acc;
    }
}

/* Direct form II transposed: b0 b1 b2 a1 a2 (a0 = 1). */
void spk_biquad_f32(const float c[5], float state[2], const float *in, float *out, unsigned n)
{
    float s1 = state[0], s2 = state[1];
    for (unsigned i = 0; i < n; ++i) {
        const float x = in[i], y = c[0] * x + s1;
        s1 = c[1] * x - c[3] * y + s2;
        s2 = c[2] * x - c[4] * y;
        out[i] = y;
    }
    state[0] = s1;
    state[1] = s2;
}

void spk_fft_twiddles(float *twiddle, unsigned n)
{
    const double step = 6.283185307179586 / (double)n;
    for (unsigned k = 0; k < n / 2u; ++k) {
        twiddle[k] = (float)cos(step * k);
        twiddle[n / 2u + k] = (float)-sin(step * k);
    }
}

void spk_fft_f32(float *re, float *im, const float *twiddle, unsigned n)
{
    for (unsigned i = 1, j = 0; i < n; ++i) { /* bit-reversed order */
        unsigned bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            const float tr = re[i], ti = im[i];
            re[i] = re[j];
            im[i] = im[j];
            re[j] = tr;
            im[j] = ti;
        }
    }
    for (unsigned len = 2; len <= n; len <<= 1) {
        const unsigned half = len / 2u, stride = n / len;
        for (unsigned start = 0; start < n; start += len)
            for (unsigned k = 0; k < half; ++k) {
                const float wr = twiddle[k * stride], wi = twiddle[n / 2u + k * stride];
                const unsigned a = start + k, b = a + half;
                const float xr = re[b] * wr - im[b] * wi, xi = re[b] * wi + im[b] * wr;
                re[b] = re[a] - xr;
                im[b] = im[a] - xi;
                re[a] += xr;
                im[a] += xi;
            }
    }
}

int64_t spk_dot_q15(const int16_t *a, const int16_t *b, unsigned n)
{
    int64_t acc = 0;
    for (unsigned i = 0; i < n; ++i) acc += (int32_t)a[i] * b[i];
    return acc;
}
