/* Exec kernel for the memory benchmark: position independent Thumb code that
 * is copied into each memory region and run there. r0 = loops; every loop runs
 * SPK_EXEC_BODY 16-bit ALU instructions, so fetch speed decides the time.
 * Returns a value so nothing is optimised away. Same code on ARMv7-M and ARMv8-M. */
    .syntax unified
    .thumb
    .section .text.spk_exec_kernel, "ax", %progbits
    .balign 8
    .global spk_exec_kernel_start
    .global spk_exec_kernel_end
    .type spk_exec_kernel_start, %function
spk_exec_kernel_start:
    movs r1, #0
    movs r2, #1
1:
    .rept 512
    adds r1, r1, r2
    .endr
    subs r0, r0, #1
    bne 1b
    mov r0, r1
    bx lr
    .balign 8
spk_exec_kernel_end:
    .size spk_exec_kernel_start, . - spk_exec_kernel_start
