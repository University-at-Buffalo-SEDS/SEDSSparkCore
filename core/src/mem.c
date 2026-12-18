/* Memory test patterns that work on any memory window. */
#include "sparkcore/cortexm.h"
#include "sparkcore/modules.h"

void spk_mem_march(spk_fault_t *f, uintptr_t base, uint32_t bytes)
{
    volatile uint32_t *const w = (volatile uint32_t *)base;
    const uint32_t n = bytes / 4u;
    f->checked += 2u * n;
    for (uint32_t i = 0; i < n; ++i) w[i] = spk_pattern((uint32_t)base + 4u * i);
    SPK_DSB();
    for (uint32_t i = 0; i < n; ++i) {
        const uint32_t addr = (uint32_t)base + 4u * i, expected = spk_pattern(addr), got = w[i];
        if (got != expected) spk_fault_note(f, addr, expected, got);
        w[i] = ~expected;
    }
    SPK_DSB();
    for (uint32_t i = n; i-- != 0u;) {
        const uint32_t addr = (uint32_t)base + 4u * i, expected = ~spk_pattern(addr), got = w[i];
        if (got != expected) spk_fault_note(f, addr, expected, got);
        w[i] = 0u;
    }
}

void spk_mem_buses(uintptr_t base, uint32_t bytes, bool bus8)
{
    spk_fault_t data = {0}, addr = {0}, lanes = {0};
    volatile uint32_t *const w = (volatile uint32_t *)base;
    const uint32_t at = (uint32_t)base;
    for (unsigned bit = 0; bit < 32u; ++bit) {
        for (unsigned inv = 0; inv < 2u; ++inv) {
            const uint32_t v = inv ? ~(1u << bit) : 1u << bit;
            w[0] = v;
            w[1] = ~v; /* so a floating bus cannot echo the value back */
            SPK_DSB();
            const uint32_t got = w[0];
            if (got != v) spk_fault_note(&data, at, v, got);
        }
    }
    data.checked = 64u;
    spk_check_faults(&data, bus8, "data lines (walking 1 and 0)");

    for (uint32_t off = 4u; off < bytes; off <<= 1) w[off / 4u] = spk_pattern(off);
    w[0] = spk_pattern(0u);
    SPK_DSB();
    for (uint32_t off = 4u; off < bytes; off <<= 1) {
        const uint32_t got = w[off / 4u];
        addr.checked++;
        if (got != spk_pattern(off)) spk_fault_note(&addr, at + off, spk_pattern(off), got);
    }
    const uint32_t first = w[0];
    addr.checked++;
    if (first != spk_pattern(0u)) spk_fault_note(&addr, at, spk_pattern(0u), first);
    spk_check_faults(&addr, bus8, "address bits (one cell per bit)");

    volatile uint8_t *const b = (volatile uint8_t *)base;
    for (unsigned lane = 0; lane < 4u; ++lane) {
        w[0] = 0xFFFFFFFFu;
        SPK_DSB();
        b[lane] = 0x00u;
        SPK_DSB();
        const uint32_t expected = ~(0xFFu << (8u * lane)), got = w[0];
        if (got != expected) spk_fault_note(&lanes, at, expected, got);
    }
    lanes.checked = 4u;
    spk_check_faults(&lanes, bus8, "byte writes (RWDS masking)");
}
