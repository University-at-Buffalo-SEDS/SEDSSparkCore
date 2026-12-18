#pragma once
/* SparkCore benchmarks (docs/benchmarks.md). They run after the hardware tests
 * and only when every test passed; each prints "  bench <metric> = <value>
 * <unit>" lines and never changes the test verdict. A board turns on the ones
 * that fit its hardware in its manifest (board.json "benchmarks"). */
#include "sparkcore/sparkcore.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ---- the benchmarks (names as in board.json) */
void spk_bench_cpu(void);     /* "cpu": SparkMark, integer CPU score */
void spk_bench_memory(void);  /* "memory": read, write, exec speed of every listed region */
void spk_bench_crypto(void);  /* "crypto": SHA-256, AES-128, CRC-32 software vs hardware, signature check */
void spk_bench_math(void);    /* "math": float FIR, biquad, FFT, integer dot product */
void spk_bench_irq(void);     /* "irq": interrupt latency */
void spk_bench_dma(void);     /* "dma": DMA copy against memcpy */
void spk_bench_adc(void);     /* "adc": ADC to buffer at the board's rate, and processing a block */
void spk_bench_storage(void); /* "storage": SD block write/read, file system write */
void spk_bench_frame(void);   /* "frame": SEDSnet (or other) frame encode/decode */

/* For the board's free interrupt line (spk_bench_port_t.irq_number). */
void spk_bench_irq_handler(void);

/* ---- helpers for benchmarks */
/* "  bench <metric> = <milli as decimal> <unit>" */
void spk_bench_result(const char *metric, int64_t milli, const char *unit);
/* Runs fn(ctx) again and again for at least min_ms (and at least once), the
 * watchdog fed in between. Cycles in all, and how many runs. */
typedef struct {
    uint64_t cycles;
    uint32_t runs;
} spk_timing_t;
spk_timing_t spk_bench_time(void (*fn)(void *ctx), void *ctx, uint32_t min_ms);
/* bytes * runs per second as MB/s (10^6) in thousandths. */
int64_t spk_bench_mbps(spk_timing_t t, uint32_t bytes);
/* Nanoseconds per run, in thousandths. */
int64_t spk_bench_ns(spk_timing_t t);

/* ---- software reference implementations (host tested) */
void spk_sha256(const uint8_t *data, size_t len, uint8_t digest[32]);
typedef struct {
    uint32_t round_keys[44];
} spk_aes128_t;
void spk_aes128_init(spk_aes128_t *aes, const uint8_t key[16]);
void spk_aes128_encrypt(const spk_aes128_t *aes, const uint8_t in[16], uint8_t out[16]);
void spk_crc32_init(void); /* builds the table once */
uint32_t spk_crc32(const uint8_t *data, size_t len); /* IEEE 802.3, as zlib */
uint32_t spk_crc32_bitwise(const uint8_t *data, size_t len);

/* SparkMark: one iteration of the integer workload from a fixed seed; returns
 * its check value (SPK_SPARKMARK_CHECK on a working CPU). */
uint16_t spk_sparkmark_iteration(uint32_t seed);
#define SPK_SPARKMARK_SEED 0x5EED5EEDu
#define SPK_SPARKMARK_CHECK 0xB6DDu /* tests/native/bench_harness.c prints it */

/* DSP kernels (float), host tested for their results. */
void spk_fir_f32(const float *coeffs, unsigned taps, const float *in, float *out, unsigned n);
void spk_biquad_f32(const float coeffs[5], float state[2], const float *in, float *out, unsigned n);
/* In place, n a power of two up to 1024; re/im separate. twiddle: n/2 cos then
 * n/2 sin values from spk_fft_twiddles(). */
void spk_fft_twiddles(float *twiddle, unsigned n);
void spk_fft_f32(float *re, float *im, const float *twiddle, unsigned n);
int64_t spk_dot_q15(const int16_t *a, const int16_t *b, unsigned n);

#ifdef __cplusplus
}
#endif
