/* SparkCore skeleton port: Thermocouple U535 (STM32U535, Cortex-M33). */
#pragma once

#include "sparkcore/modules.h"
#include "sparkcore/port.h"
#include "sparkcore/sparkcore.h"
#include "stm32u5xx.h"

/* The part of SRAM this image does not use (above the heap, below the stack). */
uintptr_t tc_free_ram(uint32_t *bytes);
