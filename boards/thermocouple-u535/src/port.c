/* SparkCore skeleton port for the Thermocouple U535: CMSIS registers only.
 *
 * What a full port adds (Thermocouple-prototype keeps these today):
 *   - its CubeMX clock set-up (HSE 16 MHz -> PLL1 96 MHz) and board_init()
 *     instead of the reset clock used here;
 *   - the board's tests (lse, adc, supply, input, cj, gpio, usb) as SparkCore
 *     test functions, described in board.json;
 *   - the HASH unit as spk_bench_port_t.sha256_hw.
 * The report block sits at BOARD_RAM_HWTEST (0x20000200) and the SWD link at
 * BOARD_RAM_SWD_LINK (0x20000400), as in the board's board_config.h. */
#include "board.h"

#include "sparkcore/swd_link.h"

extern uint32_t __spk_free_ram, _estack; /* hwtest.ld */

static volatile uint32_t s_ms, s_alive_ms;
static uint32_t s_reset_csr;
static bool s_watchdog_on;

__attribute__((section(".spk_report"))) static volatile spk_report_t s_report;

/* ------------------------------------------------------------------ text link */

static void write_text(const char *s, size_t n)
{
    const uint32_t start = s_ms;
    s_alive_ms = start;
    for (size_t sent = 0; sent < n && s_ms - start < 500u;)
        sent += spk_swd_write((const uint8_t *)s + sent, n - sent, s_ms);
}

static void fault_write(const char *s, size_t n)
{
    (void)spk_swd_write((const uint8_t *)s, n, s_ms);
}

static int read_key(void)
{
    uint8_t key = 0u;
    return spk_swd_read(&key) ? key : -1;
}

static void system_reset(void)
{
    spk_swd_close();
    const uint32_t t0 = s_ms;
    while (s_ms - t0 < 50u) {
    }
    NVIC_SystemReset();
}

/* ------------------------------------------------------------------ time, watchdog */

void SysTick_Handler(void)
{
    ++s_ms;
    /* The independent watchdog is fed while tests make progress. */
    if (s_watchdog_on && s_ms - s_alive_ms < 10000u) IWDG->KR = 0xAAAAu;
}

static uint32_t millis(void)
{
    return s_ms;
}

static uint32_t cycles(void)
{
    return DWT->CYCCNT;
}

static uint32_t cpu_hz(void)
{
    return SystemCoreClock;
}

static void alive(uint32_t now_ms)
{
    s_alive_ms = now_ms;
}

static bool reset_by_watchdog(void)
{
    return (s_reset_csr & RCC_CSR_IWDGRSTF) != 0u;
}

/* LSI 32 kHz / 64, 4095: about 8 s. */
static void watchdog_start(void)
{
    IWDG->KR = 0xCCCCu;
    IWDG->KR = 0x5555u;
    IWDG->PR = 4u;
    IWDG->RLR = 4095u;
    while (IWDG->SR != 0u) {
    }
    IWDG->KR = 0xAAAAu;
    s_alive_ms = s_ms;
    s_watchdog_on = true;
}

/* The instruction cache: the only cache on this part. */
static void caches(bool on)
{
    if (on) {
        ICACHE->CR |= ICACHE_CR_EN;
    } else {
        ICACHE->CR &= ~ICACHE_CR_EN;
        while ((ICACHE->SR & ICACHE_SR_BUSYF) != 0u) {
        }
    }
}

__attribute__((naked)) void HardFault_Handler(void)
{
    __asm volatile("b spk_hardfault_handler\n");
}

/* ------------------------------------------------------------------ memory regions */

static bool sram_prepare(void);

/* SRAM1/2 (the free part, set by sram_prepare), SRAM4 and internal flash. */
static spk_mem_region_t s_regions[] = {
    {"SRAM", 0x20003000u, 0u, SPK_MEM_READ | SPK_MEM_WRITE | SPK_MEM_EXEC, NULL, sram_prepare, NULL, NULL},
    {"SRAM4", 0x28000000u, 16u * 1024u, SPK_MEM_READ | SPK_MEM_WRITE | SPK_MEM_EXEC, NULL, NULL, NULL, NULL},
    {"internal flash", 0x08000000u, 64u * 1024u, SPK_MEM_READ | SPK_MEM_EXEC, NULL, NULL, NULL, NULL},
};

uintptr_t tc_free_ram(uint32_t *bytes)
{
    const uint32_t base = ((uint32_t)&__spk_free_ram + 31u) & ~31u;
    const uint32_t top = (uint32_t)&_estack - 16u * 1024u;
    *bytes = top > base ? (top - base) & ~31u : 0u;
    return base;
}

static bool sram_prepare(void)
{
    uint32_t bytes = 0;
    const uintptr_t base = tc_free_ram(&bytes);
    if (bytes < 4096u) return false;
    s_regions[0].base = base;
    s_regions[0].size = bytes > 64u * 1024u ? 64u * 1024u : bytes;
    return true;
}

#if SPARKCORE_BENCH_IRQ
#include "sparkcore/bench.h"
/* FMAC is not used on this board. */
void FMAC_IRQHandler(void)
{
    spk_bench_irq_handler();
}
#endif

static const spk_bench_port_t s_bench_port = {
    .irq_number = (int)FMAC_IRQn,
    .irq_priority_bits = __NVIC_PRIO_BITS,
};

/* ------------------------------------------------------------------ start */

static const spk_port_ops_t s_ops = {
    .write = write_text,
    .fault_write = fault_write,
    .read_key = read_key,
    .millis = millis,
    .cycles = cycles,
    .cpu_hz = cpu_hz,
    .alive = alive,
    .reset_by_watchdog = reset_by_watchdog,
    .link_init = spk_swd_init,
    .watchdog_start = watchdog_start,
    .system_reset = system_reset,
    .caches = caches,
};

int main(void)
{
    s_reset_csr = RCC->CSR;
    RCC->CSR |= RCC_CSR_RMVF;
    SystemCoreClockUpdate();
    SysTick_Config(SystemCoreClock / 1000u);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0u;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    RCC->AHB1ENR |= RCC_AHB1ENR_SRAM1EN;
    RCC->AHB3ENR |= RCC_AHB3ENR_SRAM4EN;
    caches(true);

    const spk_board_t board = {
        .name = SPARKCORE_BOARD_NAME,
        .firmware = SPARKCORE_FIRMWARE_ID,
        .tests = g_spk_tests,
        .test_count = g_spk_test_count,
        .benches = g_spk_benches,
        .bench_count = g_spk_bench_count,
        .regions = s_regions,
        .region_count = sizeof(s_regions) / sizeof(s_regions[0]),
        .ops = &s_ops,
        .bench_port = &s_bench_port,
        .report = &s_report,
    };
    spk_run(&board);
}
