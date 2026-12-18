#pragma once
/* SparkCore board port API (docs/porting.md). A board fills one spk_board_t and
 * calls spk_run() from its main() (or from the hook its generated main() calls
 * after the peripheral set-up). Everything here is plain C with no HAL types,
 * so the same API serves an STM32H7 with its own runner main() and an STM32U5
 * whose CubeMX main() calls the board hook. */
#include "sparkcore/pure.h"

#ifdef __cplusplus
extern "C" {
#endif

#define SPK_MAX_TESTS 16u
#define SPK_MAX_BENCHES 16u

/* ---- one hardware test: generated from the board manifest (board.json) by
 * sparkcore_add_hwtest(), so names, order and descriptions exist once. */
typedef struct {
    const char *name;
    const char *what;
    void (*run)(void);  /* pass/fail part, once */
    void (*live)(void); /* optional: polled for ever after all tests ran */
} spk_test_t;

/* ---- one benchmark: runs only when every test passed. requires: names of
 * tests (space or comma separated) that must have passed since this boot,
 * e.g. a HyperRAM benchmark needs the ram test that sets the memory up; after
 * a watchdog reset that set-up is gone, so the benchmark is skipped. NULL for none. */
typedef struct {
    const char *name;
    const char *what;
    void (*run)(void);
    const char *requires;
} spk_bench_t;

/* ---- the memory regions a board lists, for the memory benchmarks. */
enum {
    SPK_MEM_READ = 1u << 0,
    SPK_MEM_WRITE = 1u << 1, /* the benchmark may overwrite [base, base + size) */
    SPK_MEM_EXEC = 1u << 2,  /* code can run from it */
};
typedef struct {
    const char *name;
    uintptr_t base;
    uint32_t size;  /* bytes the benchmark may use (read only: may read) */
    uint32_t flags; /* SPK_MEM_* */
    const char *requires; /* test that must have passed since this boot (e.g. "ram"), or NULL */
    /* Optional: map/clock the region before, and undo it after. */
    bool (*prepare)(void);
    void (*finish)(void);
    /* Optional, for EXEC regions that are not SPK_MEM_WRITE (an XIP flash):
     * put len bytes of code at a place in the region and return its address,
     * or 0. Undone by finish(). */
    uintptr_t (*place_code)(const void *code, uint32_t len);
} spk_mem_region_t;

typedef enum {
    SPK_STATUS_RUNNING,
    SPK_STATUS_PASS,
    SPK_STATUS_FAIL,
    SPK_STATUS_INCOMPLETE,
} spk_status_t;

/* ---- what the runner needs from the board. Required: write, millis, cycles,
 * cpu_hz, alive. Everything else may be NULL. */
typedef struct {
    /* Text out: the SWD link (default; an ST-Link V2 has no UART) and/or a UART.
     * Must not block for ever when no host listens. */
    void (*write)(const char *text, size_t len);
    /* For a CPU fault handler: same as write, without interrupts or ticks. */
    void (*fault_write)(const char *text, size_t len);
    int (*read_key)(void); /* one byte from the host, -1 when none */
    uint32_t (*millis)(void);
    uint32_t (*cycles)(void); /* free-running CPU cycle counter (DWT->CYCCNT) */
    uint32_t (*cpu_hz)(void);
    /* A test is still making progress: the board's watchdog may be fed. */
    void (*alive)(uint32_t now_ms);
    /* Was the last reset the watchdog (or another stall reset)? */
    bool (*reset_by_watchdog)(void);
    /* After the runner knows whether it resumes: set up the text link
     * (keep = leave unread text of the run before the reset). */
    void (*link_init)(bool keep);
    void (*watchdog_start)(void);
    void (*start)(void); /* after the watchdog: LED engine and the like */
    void (*status)(spk_status_t status);
    /* The report block changed: e.g. clean it out of a data cache. */
    void (*report_flush)(volatile void *report, size_t size);
    void (*before_tests)(bool resumed); /* extra start-up warnings */
    void (*after_tests)(const char *verdict); /* after the summary */
    void (*idle)(void); /* polled in the final loop */
    void (*system_reset)(void); /* 'r' from the host */
    /* Memory benchmarks: caches on/off; NULL when the part has none. */
    void (*caches)(bool on);
} spk_port_ops_t;

/* ---- optional board hooks for the use-case benchmarks (bench/). A NULL hook
 * skips that measurement with the reason printed. */
typedef struct {
    /* Hardware units, each over len bytes; false on an error. */
    bool (*sha256_hw)(const uint8_t *data, size_t len, uint8_t digest[32]);
    bool (*aes128_hw)(const uint8_t key[16], const uint8_t *in, uint8_t *out, size_t len); /* ECB, len % 16 == 0 */
    bool (*crc32_hw)(const uint8_t *data, size_t len, uint32_t *crc); /* CRC-32 (IEEE, reflected) */
    /* Signature check as the bootloader does it (e.g. LaunchCore's Ed25519). */
    bool (*sig_verify)(const uint8_t sig[64], const uint8_t key[32], const uint8_t *msg, size_t len);
    const char *sig_name;
    /* SEDSnet (or other) frame codec: encode a payload into a frame, decode it
     * back. Return the length, 0 on an error. */
    size_t (*frame_encode)(const uint8_t *payload, size_t len, uint8_t *frame, size_t cap);
    size_t (*frame_decode)(const uint8_t *frame, size_t len, uint8_t *payload, size_t cap);
    const char *frame_name;
    /* Block device (SD card): scratch blocks the benchmark may overwrite and
     * must put back. 512-byte blocks. */
    bool (*block_read)(uint32_t block, uint8_t *data, uint32_t count);
    bool (*block_write)(uint32_t block, const uint8_t *data, uint32_t count);
    uint32_t (*block_scratch)(uint32_t count); /* first scratch block, or UINT32_MAX */
    /* File system write (FileX or other): write len bytes to a scratch file. */
    bool (*file_write)(const uint8_t *data, size_t len, uint32_t chunk);
    /* ADC into a buffer at `rate_hz` (DMA); returns samples taken, blocking. */
    uint32_t (*adc_capture)(uint16_t *buf, uint32_t samples, uint32_t rate_hz);
    uint32_t adc_max_rate_hz;
    /* DMA memory to memory, blocking. dst/src as the board's DMA can reach. */
    bool (*dma_copy)(void *dst, const void *src, size_t len);
    void *dma_dst, *dma_src; /* buffers the DMA can reach */
    size_t dma_len;
    /* Interrupt latency: a free interrupt line whose handler calls
     * spk_bench_irq_handler(); -1 for none. */
    int irq_number;
    uint8_t irq_priority_bits; /* NVIC priority bits of the part */
} spk_bench_port_t;

/* ---- the report block. Survives a watchdog reset (.noinit or a fixed RAM
 * address the start-up code does not clear), so a test that stalls the bus is
 * reported as hung, with the clock it tried, and the remaining tests run. */
typedef struct {
    uint32_t magic;
    uint32_t count;
    uint32_t current;  /* tests 0..count-1, then benchmarks count..count+bench_count-1 */
    uint32_t done;
    uint32_t sweep_khz;       /* clock being tried by the current test, 0 = no sweep */
    uint32_t headroom_result; /* not 0: above the firmware's clock; result if it stalls */
    uint32_t passed_khz[SPK_MAX_TESTS]; /* fastest clock that passed, 0 = no sweep */
    uint8_t results[SPK_MAX_TESTS];
    uint32_t bench_count;
    uint8_t bench_results[SPK_MAX_BENCHES];
} spk_report_t;

typedef struct {
    const char *name;     /* "H7 Prototype": "HWTEST START: H7 Prototype hardware test, ..." */
    const char *firmware; /* board repo commit (SPARKCORE_FIRMWARE_ID from CMake) */
    const spk_test_t *tests;
    unsigned test_count;
    const spk_bench_t *benches;
    unsigned bench_count;
    const spk_mem_region_t *regions;
    unsigned region_count;
    const spk_port_ops_t *ops;
    const spk_bench_port_t *bench_port; /* NULL: no use-case hooks */
    volatile spk_report_t *report;
} spk_board_t;

/* Runs every compiled-in test, then the benchmarks, then the final loop with
 * the live tests. Never returns. */
__attribute__((noreturn)) void spk_run(const spk_board_t *board);

/* The board being run (for modules and benchmarks). */
const spk_board_t *spk_board(void);

/* For the board's HardFault handler: prints the fault and waits for the
 * watchdog. frame: the stacked registers. spk_hardfault_handler() is a naked
 * handler that picks the right stack and calls it; a board can use it as its
 * HardFault_Handler or call spk_fault_report() from its own. */
__attribute__((noreturn)) void spk_fault_report(const uint32_t *frame);
void spk_hardfault_handler(void);

/* Generated by sparkcore_add_hwtest() from the board manifest. */
extern const spk_test_t g_spk_tests[];
extern const unsigned g_spk_test_count;
extern const spk_bench_t g_spk_benches[];
extern const unsigned g_spk_bench_count;

#ifdef __cplusplus
}
#endif
