/* "crypto": SHA-256, AES-128 and CRC-32 in software and, where the board has
 * the unit, in hardware; and the signature check its bootloader uses. */
#include "sparkcore/bench.h"

#include <string.h>

#define LEN 4096u

static uint8_t s_data[LEN] __attribute__((aligned(32)));
static uint8_t s_out[LEN] __attribute__((aligned(32)));
static spk_aes128_t s_aes;
static const spk_bench_port_t *s_port;
static bool s_ok;

static const uint8_t KEY[16] = {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
                                0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F};

static void sha_sw(void *ctx)
{
    spk_sha256(s_data, LEN, ctx);
}

static void sha_hw(void *ctx)
{
    s_ok = s_port->sha256_hw(s_data, LEN, ctx) && s_ok;
}

static void aes_sw(void *ctx)
{
    (void)ctx;
    for (unsigned i = 0; i < LEN; i += 16u) spk_aes128_encrypt(&s_aes, s_data + i, s_out + i);
}

static void aes_hw(void *ctx)
{
    (void)ctx;
    s_ok = s_port->aes128_hw(KEY, s_data, s_out, LEN) && s_ok;
}

static void crc_sw(void *ctx)
{
    *(uint32_t *)ctx = spk_crc32(s_data, LEN);
}

static void crc_hw(void *ctx)
{
    s_ok = s_port->crc32_hw(s_data, LEN, ctx) && s_ok;
}

/* RFC 8032 7.1 TEST 2: public key, message 0x72, signature (a published test vector). */
static const uint8_t SIG_KEY[32] = {0x3d, 0x40, 0x17, 0xc3, 0xe8, 0x43, 0x89, 0x5a, 0x92, 0xb7, 0x0a, 0xa7, 0x4d, 0x1b, 0x7e, 0xbc,
                                    0x9c, 0x98, 0x2c, 0xcf, 0x2e, 0xc4, 0x96, 0x8c, 0xc0, 0xcd, 0x55, 0xf1, 0x2a, 0xf4, 0x66, 0x0c};
static const uint8_t SIG[64] = {0x92, 0xa0, 0x09, 0xa9, 0xf0, 0xd4, 0xca, 0xb8, 0x72, 0x0e, 0x82, 0x0b, 0x5f, 0x64, 0x25, 0x40,
                                0xa2, 0xb2, 0x7b, 0x54, 0x16, 0x50, 0x3f, 0x8f, 0xb3, 0x76, 0x22, 0x23, 0xeb, 0xdb, 0x69, 0xda,
                                0x08, 0x5a, 0xc1, 0xe4, 0x3e, 0x15, 0x99, 0x6e, 0x45, 0x8f, 0x36, 0x13, 0xd0, 0xf1, 0x1d, 0x8c,
                                0x38, 0x7b, 0x2e, 0xae, 0xb4, 0x30, 0x2a, 0xee, 0xb0, 0x0d, 0x29, 0x16, 0x12, 0xbb, 0x0c, 0x00};
static const uint8_t SIG_MSG[1] = {0x72};

static void sig(void *ctx)
{
    (void)ctx;
    s_ok = s_port->sig_verify(SIG, SIG_KEY, SIG_MSG, sizeof(SIG_MSG)) && s_ok;
}

static void rate(const char *metric, void (*fn)(void *), void *ctx)
{
    const spk_timing_t t = spk_bench_time(fn, ctx, 250u);
    spk_bench_result(metric, spk_bench_mbps(t, LEN), "MB/s");
}

void spk_bench_crypto(void)
{
    static const spk_bench_port_t none = {.irq_number = -1};
    s_port = spk_board()->bench_port != NULL ? spk_board()->bench_port : &none;
    for (unsigned i = 0; i < LEN; ++i) s_data[i] = (uint8_t)(i * 31u + 7u);

    /* Known answers first: a unit that is fast but wrong is not measured. */
    static const uint8_t abc_sha256[32] = {0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea, 0x41, 0x41, 0x40,
                                           0xde, 0x5d, 0xae, 0x22, 0x23, 0xb0, 0x03, 0x61, 0xa3, 0x96, 0x17,
                                           0x7a, 0x9c, 0xb4, 0x10, 0xff, 0x61, 0xf2, 0x00, 0x15, 0xad};
    uint8_t d_sw[32], d_hw[32];
    spk_sha256((const uint8_t *)"abc", 3u, d_sw);
    const bool sha_good = spk_check(memcmp(d_sw, abc_sha256, 32u) == 0, "software SHA-256: test vector");
    if (sha_good) rate("sha256-sw", sha_sw, d_sw);
    if (s_port->sha256_hw == NULL) {
        spk_info("no SHA-256 hardware hook: hardware SHA-256 not measured");
    } else {
        spk_sha256(s_data, LEN, d_sw);
        s_ok = s_port->sha256_hw(s_data, LEN, d_hw);
        if (spk_check(s_ok && memcmp(d_sw, d_hw, 32u) == 0, "hardware SHA-256 agrees with software over 4 KiB")) {
            rate("sha256-hw", sha_hw, d_hw);
            spk_check(s_ok, "hardware SHA-256: no errors while measuring");
        }
    }

    static const uint8_t plain[16] = {0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77,
                                      0x88, 0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff};
    static const uint8_t cipher[16] = {0x69, 0xc4, 0xe0, 0xd8, 0x6a, 0x7b, 0x04, 0x30,
                                       0xd8, 0xcd, 0xb7, 0x80, 0x70, 0xb4, 0xc5, 0x5a};
    uint8_t block[16];
    spk_aes128_init(&s_aes, KEY);
    spk_aes128_encrypt(&s_aes, plain, block);
    if (spk_check(memcmp(block, cipher, 16u) == 0, "software AES-128: FIPS-197 test vector")) rate("aes128-ecb-sw", aes_sw, NULL);
    if (s_port->aes128_hw == NULL) {
        spk_info("no AES hardware hook: hardware AES not measured");
    } else {
        static uint8_t hw[LEN] __attribute__((aligned(32)));
        aes_sw(NULL);
        s_ok = s_port->aes128_hw(KEY, s_data, hw, LEN);
        if (spk_check(s_ok && memcmp(hw, s_out, LEN) == 0, "hardware AES-128 agrees with software over 4 KiB")) {
            rate("aes128-ecb-hw", aes_hw, NULL);
            spk_check(s_ok, "hardware AES-128: no errors while measuring");
        }
    }

    uint32_t crc = 0u, crc_h = 0u;
    if (spk_check(spk_crc32((const uint8_t *)"123456789", 9u) == 0xCBF43926u, "software CRC-32: check value 0xCBF43926"))
        rate("crc32-sw", crc_sw, &crc);
    if (s_port->crc32_hw == NULL) {
        spk_info("no CRC hardware hook: hardware CRC not measured");
    } else {
        s_ok = s_port->crc32_hw(s_data, LEN, &crc_h);
        if (spk_check(s_ok && crc_h == spk_crc32(s_data, LEN), "hardware CRC-32 agrees with software over 4 KiB")) {
            rate("crc32-hw", crc_hw, &crc_h);
            spk_check(s_ok, "hardware CRC-32: no errors while measuring");
        }
    }

    if (s_port->sig_verify == NULL) {
        spk_info("no signature hook: signature check not measured");
        return;
    }
    const char *name = s_port->sig_name != NULL ? s_port->sig_name : "signature";
    uint8_t bad[64];
    memcpy(bad, SIG, sizeof(bad));
    bad[10] ^= 0x01u;
    s_ok = true;
    const bool good = s_port->sig_verify(SIG, SIG_KEY, SIG_MSG, sizeof(SIG_MSG));
    const bool refused = !s_port->sig_verify(bad, SIG_KEY, SIG_MSG, sizeof(SIG_MSG));
    if (spk_check(good && refused, "%s: RFC 8032 test 2 accepted, a changed signature refused", name)) {
        const spk_timing_t t = spk_bench_time(sig, NULL, 500u);
        spk_check(s_ok, "%s: every check passed while measuring", name);
        spk_bench_result("verify", spk_bench_ns(t) / 1000000, "ms");
    }
}
