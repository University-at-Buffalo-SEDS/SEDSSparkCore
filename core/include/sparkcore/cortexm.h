#pragma once
/* Architectural Cortex-M registers (ARMv7-M and ARMv8-M Mainline), so the
 * generic parts need no device header. */
#include <stdint.h>

#define SPK_REG32(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
#define SPK_SCB_CFSR SPK_REG32(0xE000ED28u)
#define SPK_SCB_BFAR SPK_REG32(0xE000ED38u)
#define SPK_DWT_CYCCNT SPK_REG32(0xE0001004u)
#define SPK_NVIC_ISER(n) SPK_REG32(0xE000E100u + 4u * (n))
#define SPK_NVIC_ICER(n) SPK_REG32(0xE000E180u + 4u * (n))
#define SPK_NVIC_ISPR(n) SPK_REG32(0xE000E200u + 4u * (n))
#define SPK_NVIC_ICPR(n) SPK_REG32(0xE000E280u + 4u * (n))
#define SPK_NVIC_IPR8(n) (*(volatile uint8_t *)(uintptr_t)(0xE000E400u + (n)))
#define SPK_NVIC_STIR SPK_REG32(0xE000EF00u)

#if defined(__arm__) && !defined(SPARKCORE_HOST_TEST)
#define SPK_DSB() __asm volatile("dsb" ::: "memory")
#define SPK_ISB() __asm volatile("isb" ::: "memory")
#else
#define SPK_DSB() __sync_synchronize()
#define SPK_ISB() __sync_synchronize()
#endif
