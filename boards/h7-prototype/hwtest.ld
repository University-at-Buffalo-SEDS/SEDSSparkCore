/* Hardware test firmware: the first internal flash sectors (128 KiB each),
 * enough for every test and benchmark. It overwrites the bootloader and the
 * start of the internal application area; the board needs a normal full SWD
 * reflash (bootloader included) afterwards. Data and stack in AXI
 * SRAM; the top 8 KiB of DTCM carry the report to an ST-Link (SparkCore swd_link.h, board.json swd_link_base);
 * ITCM, the rest of DTCM and SRAM1-4 stay free for the h7 test and DMA buffers. */
ENTRY(Reset_Handler)
MEMORY
{
  FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 256K /* 2 sectors; keep whole sectors */
  RAM   (rwx) : ORIGIN = 0x24000000, LENGTH = 320K
}
_estack = ORIGIN(RAM) + LENGTH(RAM);
__spk_flash_start = ORIGIN(FLASH);
__spk_flash_end = ORIGIN(FLASH) + LENGTH(FLASH);
/* Scratch the tests and benchmarks write: the HyperFlash test sector (flash
 * test, memory benchmark exec kernel). Same values as test_memory.c
 * (FLASH_MAP + FLASH_TEST_OFFSET, FLASH_SECTOR; tests/test_ports.py checks). */
__spk_scratch_start = 0x93000000;
__spk_scratch_end = 0x93000000 + 0x40000;
_Min_Heap_Size = 0x1000;
_Min_Stack_Size = 0x4000;
SECTIONS
{
  .isr_vector : { . = ALIGN(4); KEEP(*(.isr_vector)) . = ALIGN(4); } >FLASH
  .text : { . = ALIGN(4); *(.text) *(.text*) *(.glue_7) *(.glue_7t) *(.eh_frame) KEEP(*(.init)) KEEP(*(.fini)) . = ALIGN(4); _etext = .; } >FLASH
  .rodata : { . = ALIGN(4); *(.rodata) *(.rodata*) . = ALIGN(4); } >FLASH
  .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } >FLASH
  .ARM : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } >FLASH
  .preinit_array : { PROVIDE_HIDDEN(__preinit_array_start = .); KEEP(*(.preinit_array*)) PROVIDE_HIDDEN(__preinit_array_end = .); } >FLASH
  .init_array : { PROVIDE_HIDDEN(__init_array_start = .); KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array*)) PROVIDE_HIDDEN(__init_array_end = .); } >FLASH
  .fini_array : { PROVIDE_HIDDEN(__fini_array_start = .); KEEP(*(SORT(.fini_array.*))) KEEP(*(.fini_array*)) PROVIDE_HIDDEN(__fini_array_end = .); } >FLASH
  _sidata = LOADADDR(.data);
  .data : { . = ALIGN(4); _sdata = .; *(.data) *(.data*) *(.RamFunc) *(.RamFunc*) . = ALIGN(4); _edata = .; } >RAM AT> FLASH
  .bss (NOLOAD) : { . = ALIGN(4); _sbss = .; __bss_start__ = _sbss; *(.bss) *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; __bss_end__ = _ebss; } >RAM
  .noinit (NOLOAD) : { . = ALIGN(32); *(.noinit*) . = ALIGN(32); } >RAM /* kept over a watchdog reset */
  ._heap (NOLOAD) : { . = ALIGN(32); PROVIDE(end = .); PROVIDE(_end = .); . = . + _Min_Heap_Size; . = ALIGN(32); __hwt_free_ram = .; } >RAM
  ._stack (NOLOAD) : { . = . + _Min_Stack_Size; . = ALIGN(8); } >RAM
  .ARM.attributes 0 : { *(.ARM.attributes) }
}
__spk_image_end = LOADADDR(.data) + SIZEOF(.data);
ASSERT(LENGTH(FLASH) % 0x20000 == 0, "the test image must be a whole number of 128 KiB sectors")
ASSERT(__spk_flash_end <= 0x08100000, "the test image is larger than the internal flash")
ASSERT(__spk_image_end <= __spk_flash_end, "the test image does not fit its flash region")
ASSERT(__spk_scratch_end <= __spk_flash_start || __spk_scratch_start >= __spk_flash_end,
       "the test image overlaps the sectors the tests write")
