/* Host-only fixture port (Cortex-M7 class board): one function per test of
 * board.json, so the host tests can check the manifest against the sources
 * and compile them against SparkCore's headers. Never built for a chip; the
 * real ports are in the board repositories (H7-Prototype/HwTest). */
#include "sparkcore/modules.h"
#include "sparkcore/sparkcore.h"

static const uint32_t s_core_khz[] = {50000u, 200000u, 400000u, 520000u, 550000u};

void test_h7_run(void)
{
    for (unsigned i = 0; i < sizeof(s_core_khz) / sizeof(s_core_khz[0]); ++i) {
        spk_sweep_step(s_core_khz[i], s_core_khz[i] > 520000u);
        spk_sweep_passed(s_core_khz[i]);
    }
    spk_check(true, "device ID 0x483");
}

void test_ram_run(void) { spk_check(true, "external RAM"); }
void test_flash_run(void) { spk_check(true, "external flash"); }
void test_adc_run(void) { spk_check(true, "ADC reference"); }
void test_adc_live(void) { spk_printf("adc: IN1 1.000 V\r\n"); }
void test_sd_run(void) { spk_skip("no card"); }
void test_can_run(void) { spk_check(true, "CAN loopback"); }
void test_header_run(void) { spk_check(true, "no shorts"); }
void test_led_fun_run(void) { spk_info("light show"); }
void test_usb_run(void) { spk_check(true, "enumerated"); }
void test_uart_run(void) { spk_check(true, "loop-back"); }
