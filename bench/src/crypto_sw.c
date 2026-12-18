/* Software SHA-256 (FIPS 180-4), AES-128 encryption (FIPS 197) and CRC-32,
 * written for SparkCore as the reference the hardware units are measured
 * against. Plain portable C, tested on the host against the standards' vectors. */
#include "sparkcore/bench.h"

#include <string.h>

/* ------------------------------------------------------------------ SHA-256 */

static const uint32_t K256[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};

static uint32_t ror(uint32_t x, unsigned n)
{
    return (x >> n) | (x << (32u - n));
}

static void sha256_block(uint32_t h[8], const uint8_t *p)
{
    uint32_t w[64];
    for (unsigned i = 0; i < 16u; ++i)
        w[i] = (uint32_t)p[4u * i] << 24 | (uint32_t)p[4u * i + 1u] << 16 | (uint32_t)p[4u * i + 2u] << 8 | p[4u * i + 3u];
    for (unsigned i = 16; i < 64u; ++i) {
        const uint32_t s0 = ror(w[i - 15u], 7) ^ ror(w[i - 15u], 18) ^ (w[i - 15u] >> 3);
        const uint32_t s1 = ror(w[i - 2u], 17) ^ ror(w[i - 2u], 19) ^ (w[i - 2u] >> 10);
        w[i] = w[i - 16u] + s0 + w[i - 7u] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], k = h[7];
    for (unsigned i = 0; i < 64u; ++i) {
        const uint32_t t1 = k + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
        const uint32_t t2 = (ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        k = g;
        g = f;
        f = e;
        e = d + t1;
        d = c;
        c = b;
        b = a;
        a = t1 + t2;
    }
    h[0] += a;
    h[1] += b;
    h[2] += c;
    h[3] += d;
    h[4] += e;
    h[5] += f;
    h[6] += g;
    h[7] += k;
}

void spk_sha256(const uint8_t *data, size_t len, uint8_t digest[32])
{
    uint32_t h[8] = {0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au, 0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u};
    size_t done = 0;
    for (; len - done >= 64u; done += 64u) sha256_block(h, data + done);
    uint8_t tail[128] = {0};
    const size_t rest = len - done;
    memcpy(tail, data + done, rest);
    tail[rest] = 0x80u;
    const size_t total = rest + 9u <= 64u ? 64u : 128u;
    const uint64_t bits = (uint64_t)len * 8u;
    for (unsigned i = 0; i < 8u; ++i) tail[total - 1u - i] = (uint8_t)(bits >> (8u * i));
    sha256_block(h, tail);
    if (total == 128u) sha256_block(h, tail + 64);
    for (unsigned i = 0; i < 8u; ++i) {
        digest[4u * i] = (uint8_t)(h[i] >> 24);
        digest[4u * i + 1u] = (uint8_t)(h[i] >> 16);
        digest[4u * i + 2u] = (uint8_t)(h[i] >> 8);
        digest[4u * i + 3u] = (uint8_t)h[i];
    }
}

/* ------------------------------------------------------------------ AES-128 */

static uint8_t s_sbox[256];
static bool s_sbox_ready;

static uint8_t xtime(uint8_t x)
{
    return (uint8_t)((x << 1) ^ ((x & 0x80u) != 0u ? 0x1Bu : 0u));
}

static uint8_t gmul(uint8_t a, uint8_t b)
{
    uint8_t p = 0;
    for (unsigned i = 0; i < 8u; ++i) {
        if (b & 1u) p ^= a;
        a = xtime(a);
        b >>= 1;
    }
    return p;
}

/* The S-box from its definition: multiplicative inverse in GF(2^8), then the
 * affine map (FIPS 197 5.1.1), so no table has to be typed in. */
static void sbox_init(void)
{
    for (unsigned x = 0; x < 256u; ++x) {
        uint8_t inv = 0;
        for (unsigned y = 1; x != 0u && y < 256u; ++y)
            if (gmul((uint8_t)x, (uint8_t)y) == 1u) {
                inv = (uint8_t)y;
                break;
            }
        uint8_t s = inv;
        for (unsigned r = 1; r <= 4u; ++r) s ^= (uint8_t)((inv << r) | (inv >> (8u - r)));
        s_sbox[x] = (uint8_t)(s ^ 0x63u);
    }
    s_sbox_ready = true;
}

void spk_aes128_init(spk_aes128_t *aes, const uint8_t key[16])
{
    if (!s_sbox_ready) sbox_init();
    uint32_t *w = aes->round_keys;
    for (unsigned i = 0; i < 4u; ++i)
        w[i] = (uint32_t)key[4u * i] << 24 | (uint32_t)key[4u * i + 1u] << 16 | (uint32_t)key[4u * i + 2u] << 8 | key[4u * i + 3u];
    uint8_t rcon = 1u;
    for (unsigned i = 4; i < 44u; ++i) {
        uint32_t t = w[i - 1u];
        if (i % 4u == 0u) {
            t = (t << 8) | (t >> 24);
            t = (uint32_t)s_sbox[t >> 24] << 24 | (uint32_t)s_sbox[(t >> 16) & 0xFFu] << 16 |
                (uint32_t)s_sbox[(t >> 8) & 0xFFu] << 8 | s_sbox[t & 0xFFu];
            t ^= (uint32_t)rcon << 24;
            rcon = xtime(rcon);
        }
        w[i] = w[i - 4u] ^ t;
    }
}

static void add_round_key(uint8_t s[16], const uint32_t *k)
{
    for (unsigned c = 0; c < 4u; ++c)
        for (unsigned r = 0; r < 4u; ++r) s[4u * c + r] ^= (uint8_t)(k[c] >> (24u - 8u * r));
}

void spk_aes128_encrypt(const spk_aes128_t *aes, const uint8_t in[16], uint8_t out[16])
{
    uint8_t s[16], t[16];
    memcpy(s, in, 16u);
    add_round_key(s, aes->round_keys);
    for (unsigned round = 1; round <= 10u; ++round) {
        for (unsigned i = 0; i < 16u; ++i) s[i] = s_sbox[s[i]];
        for (unsigned c = 0; c < 4u; ++c) /* ShiftRows: row r moves left by r */
            for (unsigned r = 0; r < 4u; ++r) t[4u * c + r] = s[4u * ((c + r) % 4u) + r];
        if (round != 10u) {
            for (unsigned c = 0; c < 4u; ++c) { /* MixColumns */
                const uint8_t *a = &t[4u * c];
                const uint8_t a0 = a[0], a1 = a[1], a2 = a[2], a3 = a[3], all = a0 ^ a1 ^ a2 ^ a3;
                s[4u * c] = (uint8_t)(a0 ^ all ^ xtime((uint8_t)(a0 ^ a1)));
                s[4u * c + 1u] = (uint8_t)(a1 ^ all ^ xtime((uint8_t)(a1 ^ a2)));
                s[4u * c + 2u] = (uint8_t)(a2 ^ all ^ xtime((uint8_t)(a2 ^ a3)));
                s[4u * c + 3u] = (uint8_t)(a3 ^ all ^ xtime((uint8_t)(a3 ^ a0)));
            }
        } else {
            memcpy(s, t, 16u);
        }
        add_round_key(s, aes->round_keys + 4u * round);
    }
    memcpy(out, s, 16u);
}

/* ------------------------------------------------------------------ CRC-32 */

static uint32_t s_crc_table[256];
static bool s_crc_ready;

void spk_crc32_init(void)
{
    for (uint32_t i = 0; i < 256u; ++i) {
        uint32_t c = i;
        for (unsigned k = 0; k < 8u; ++k) c = (c & 1u) != 0u ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        s_crc_table[i] = c;
    }
    s_crc_ready = true;
}

uint32_t spk_crc32(const uint8_t *data, size_t len)
{
    if (!s_crc_ready) spk_crc32_init();
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; ++i) c = s_crc_table[(c ^ data[i]) & 0xFFu] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

uint32_t spk_crc32_bitwise(const uint8_t *data, size_t len)
{
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; ++i) {
        c ^= data[i];
        for (unsigned k = 0; k < 8u; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
    }
    return c ^ 0xFFFFFFFFu;
}
