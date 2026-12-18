/* Skeleton tests for the Thermocouple U535: enough to show the module API on
 * a Cortex-M33. The board's real tests stay in Thermocouple-prototype/HwTest. */
#include "board.h"

#define DEVICE_ID 0x455u

void test_mcu_run(void)
{
    const uint32_t id = DBGMCU->IDCODE & DBGMCU_IDCODE_DEV_ID;
    spk_check(id == DEVICE_ID, "device ID 0x%03lX (expected 0x%03X, STM32U535/545)", (unsigned long)id, DEVICE_ID);
    const uint32_t kib = *(const volatile uint16_t *)FLASHSIZE_BASE;
    spk_check(kib == 256u || kib == 512u, "%lu KiB of flash", (unsigned long)kib);
    const volatile uint32_t *uid = (const volatile uint32_t *)UID_BASE;
    spk_info("unique ID %08lX%08lX%08lX", (unsigned long)uid[2], (unsigned long)uid[1], (unsigned long)uid[0]);

    uint32_t bytes = 0;
    const uintptr_t base = tc_free_ram(&bytes);
    spk_fault_t f = {0};
    spk_doing("march over %lu KiB of free SRAM", (unsigned long)(bytes / 1024u));
    spk_mem_march(&f, base, bytes);
    spk_check_faults(&f, false, "free SRAM");
}

/* FDCAN1 on PB8/PB9. On this board TX and RX are crossed (Thermocouple-prototype
 * docs), so the controller's RX pin PB8 is the one that drives the transceiver. */
#define CAN_DRIVE_BIT 8u
#define CAN_SENSE_BIT 9u

static void can_drive(bool high)
{
    GPIOB->BSRR = high ? 1u << CAN_DRIVE_BIT : 1u << (CAN_DRIVE_BIT + 16u);
}

static bool can_sense(void)
{
    return (GPIOB->IDR & (1u << CAN_SENSE_BIT)) != 0u;
}

void test_can_run(void)
{
    RCC->AHB2ENR1 |= RCC_AHB2ENR1_GPIOBEN;
    (void)RCC->AHB2ENR1;
    can_drive(true);
    MODIFY_REG(GPIOB->MODER, 3u << (2u * CAN_DRIVE_BIT), 1u << (2u * CAN_DRIVE_BIT)); /* output */
    MODIFY_REG(GPIOB->MODER, 3u << (2u * CAN_SENSE_BIT), 0u);                         /* input */
    spk_delay_ms(1u);
    static const spk_echo_t echo = {.drive = can_drive, .sense = can_sense, .pulses = 20u, .low_us = 5u, .gap_us = 100u};
    const spk_echo_result_t e = spk_echo(&echo);
    spk_check(e.recessive_ok == 20u, "bus idles recessive (%u/20)", e.recessive_ok);
    spk_check(e.dominant_ok == 20u, "transceiver echoes dominant bits (%u/20)", e.dominant_ok);
    MODIFY_REG(GPIOB->MODER, 3u << (2u * CAN_DRIVE_BIT), 3u << (2u * CAN_DRIVE_BIT)); /* analog again */
    MODIFY_REG(GPIOB->MODER, 3u << (2u * CAN_SENSE_BIT), 3u << (2u * CAN_SENSE_BIT));
}
