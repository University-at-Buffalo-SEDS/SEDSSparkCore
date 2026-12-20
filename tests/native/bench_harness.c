/* Host harness for the software reference code of the benchmarks
 * (bench/src/crypto_sw.c, sparkmark.c, dsp.c): tests/test_native.py. */
#include "sparkcore/bench.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void hex(const uint8_t *d, size_t n, char *out)
{
    for (size_t i = 0; i < n; ++i) snprintf(out + 2u * i, 3u, "%02x", d[i]); /* macOS deprecates sprintf: -Werror */
}

int main(void)
{
    char text[200];
    uint8_t digest[32];
    /* FIPS 180-4 examples, and the lengths where the padding needs a second block. */
    spk_sha256((const uint8_t *)"abc", 3u, digest);
    hex(digest, 32u, text);
    assert(strcmp(text, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad") == 0);
    spk_sha256((const uint8_t *)"", 0u, digest);
    hex(digest, 32u, text);
    assert(strcmp(text, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855") == 0);
    const char *two = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    spk_sha256((const uint8_t *)two, strlen(two), digest);
    hex(digest, 32u, text);
    assert(strcmp(text, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1") == 0);
    static uint8_t million[1000000];
    memset(million, 'a', sizeof(million));
    spk_sha256(million, sizeof(million), digest);
    hex(digest, 32u, text);
    assert(strcmp(text, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0") == 0);

    /* FIPS 197 appendix C.1 and appendix B. */
    static const uint8_t key[16] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};
    static const uint8_t plain[16] = {0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77,
                                      0x88, 0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff};
    spk_aes128_t aes;
    uint8_t out[16];
    spk_aes128_init(&aes, key);
    spk_aes128_encrypt(&aes, plain, out);
    hex(out, 16u, text);
    assert(strcmp(text, "69c4e0d86a7b0430d8cdb78070b4c55a") == 0);
    static const uint8_t key_b[16] = {0x2b, 0x7e, 0x15, 0x16, 0x28, 0xae, 0xd2, 0xa6,
                                      0xab, 0xf7, 0x15, 0x88, 0x09, 0xcf, 0x4f, 0x3c};
    static const uint8_t in_b[16] = {0x32, 0x43, 0xf6, 0xa8, 0x88, 0x5a, 0x30, 0x8d,
                                     0x31, 0x31, 0x98, 0xa2, 0xe0, 0x37, 0x07, 0x34};
    spk_aes128_init(&aes, key_b);
    spk_aes128_encrypt(&aes, in_b, out);
    hex(out, 16u, text);
    assert(strcmp(text, "3925841d02dc09fbdc118597196a0b32") == 0);

    /* CRC-32 check value, and the table against the bit-by-bit version. */
    assert(spk_crc32((const uint8_t *)"123456789", 9u) == 0xCBF43926u);
    assert(spk_crc32_bitwise((const uint8_t *)"123456789", 9u) == 0xCBF43926u);
    assert(spk_crc32(million, 4096u) == spk_crc32_bitwise(million, 4096u));

    /* FFT: a cosine at bin 8 lands there with magnitude n/2; FIR of a constant. */
    enum { N = 256 };
    static float re[N], im[N], tw[N];
    spk_fft_twiddles(tw, N);
    for (unsigned i = 0; i < N; ++i) {
        re[i] = (float)cos(6.283185307179586 * 8.0 * i / N);
        im[i] = 0.0f;
    }
    spk_fft_f32(re, im, tw, N);
    for (unsigned i = 0; i < N; ++i) {
        const float m = sqrtf(re[i] * re[i] + im[i] * im[i]);
        assert((i == 8u || i == N - 8u) ? fabsf(m - N / 2.0f) < 0.01f : m < 0.01f);
    }
    float c[4] = {0.25f, 0.25f, 0.25f, 0.25f}, x[8] = {2, 2, 2, 2, 2, 2, 2, 2}, y[8] = {0};
    spk_fir_f32(c, 4u, x, y, 8u);
    for (unsigned i = 0; i < 5u; ++i) assert(fabsf(y[i] - 2.0f) < 1e-6f);
    const float pass[5] = {1.0f, 0.0f, 0.0f, 0.0f, 0.0f};
    float state[2] = {0, 0};
    spk_biquad_f32(pass, state, x, y, 8u);
    assert(y[7] == 2.0f);
    const int16_t qa[3] = {1000, -2000, 3000}, qb[3] = {4, 5, -6};
    assert(spk_dot_q15(qa, qb, 3u) == 4000 - 10000 - 18000);

    /* SparkMark: the same check value every time; a different seed differs. */
    const uint16_t check = spk_sparkmark_iteration(SPK_SPARKMARK_SEED);
    assert(spk_sparkmark_iteration(SPK_SPARKMARK_SEED) == check);
    assert(spk_sparkmark_iteration(SPK_SPARKMARK_SEED + 1u) != check);
    printf("sparkmark 0x%04X\n", check);
    return 0;
}
