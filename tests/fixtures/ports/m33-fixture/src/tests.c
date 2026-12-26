/* Host-only fixture port (Cortex-M33 class board): one function per test of
 * board.json, compiled against SparkCore's headers by the host tests. Never
 * built for a chip; the real port is Thermocouple-prototype/HwTest. */
#include "sparkcore/modules.h"
#include "sparkcore/sparkcore.h"

static const uint32_t s_spi_khz[] = {187u, 375u, 750u, 1500u, 3000u, 6000u};

void test_mcu_run(void) { spk_check(true, "device ID 0x455"); }
void test_lse_run(void) { spk_check(true, "32.768 kHz oscillator runs"); }

void test_adc_run(void)
{
    for (unsigned i = 0; i < sizeof(s_spi_khz) / sizeof(s_spi_khz[0]); ++i) {
        spk_sweep_step(s_spi_khz[i], false);
        spk_sweep_passed(s_spi_khz[i]);
    }
}

void test_input_run(void) { spk_check(true, "bias"); }
void test_input_live(void) { spk_printf("input: 0 uV\r\n"); }
void test_gpio_run(void) { spk_check(true, "no shorts"); }
void test_usb_run(void) { spk_check(true, "enumerated"); }
