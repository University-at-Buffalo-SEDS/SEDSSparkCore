#pragma once
/*
 * Text and bytes over the SWD pins, for a probe without a serial port (ST-Link
 * V2): the default report link of SparkCore. The probe reads and writes two
 * rings in RAM while the CPU runs. Host side: host/sparkcore/swd.py.
 *
 * The control block has the SEGGER RTT layout (one up and one down channel),
 * so other RTT tools work too. It sits at SPARKCORE_SWD_LINK_BASE, which the
 * board sets (board.json "swd_link_base"): RAM that is never cached and that
 * the start-up code does not clear, so text survives a watchdog reset.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef SPARKCORE_SWD_LINK_BASE
#error "Set SPARKCORE_SWD_LINK_BASE (board.json swd_link_base)"
#endif

#define SPK_SWD_BASE SPARKCORE_SWD_LINK_BASE
#define SPK_SWD_RESERVED 0x2000u /* the board reserves this much at the base */
#define SPK_SWD_UP_SIZE 4096u
#define SPK_SWD_DOWN_SIZE 1024u
#define SPK_SWD_HOST_TIMEOUT_MS 2000u

typedef struct {
    uint32_t name, buffer, size;
    volatile uint32_t wr, rd;
    uint32_t flags;
} spk_swd_ring_t;

typedef struct {
    volatile uint32_t id[4]; /* "SEGGER RTT"; its first word is written last */
    uint32_t up_count, down_count;
    spk_swd_ring_t up, down;
    volatile uint32_t host_beat; /* the host changes it at least once a second */
    uint32_t spare;
    uint8_t up_data[SPK_SWD_UP_SIZE];
    uint8_t down_data[SPK_SWD_DOWN_SIZE];
} spk_swd_link_t;
_Static_assert(offsetof(spk_swd_link_t, up) == 24u && offsetof(spk_swd_link_t, down) == 48u &&
               offsetof(spk_swd_link_t, host_beat) == 72u && offsetof(spk_swd_link_t, up_data) == 80u, "RTT layout");
_Static_assert(sizeof(spk_swd_link_t) <= SPK_SWD_RESERVED, "SWD link area");

/* keep: after a watchdog reset, leave text the host has not read yet. */
void spk_swd_init(bool keep);
void spk_swd_close(void);
bool spk_swd_attached(uint32_t now_ms);
/* Returns the bytes taken. With a host attached that is what fits; without one
 * everything is taken and the oldest text is dropped. */
size_t spk_swd_write(const uint8_t *data, size_t len, uint32_t now_ms);
bool spk_swd_read(uint8_t *byte);
