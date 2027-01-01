// OpenIHU SDK - whole-number division for the IHU 3.0, whose Cortex-A9 has no instruction for it.
// The same code as ihu/divide.s of samples/dim-custom-image.
//
// Built for that processor, the compiler calls these two (the Windows ARM names and registers):
//   r0 = divisor, r1 = dividend   ->   r0 = quotient, r1 = remainder
// It looks for a divisor of 0 itself, before the call; here that gives 0 and the dividend.
    .syntax unified
    .thumb
    .text

    .globl __rt_udiv
    .p2align 2
    .thumb_func
__rt_udiv:
    mov     r2, r0                  // the divisor, moved up to the dividend's highest bit
    mov     r3, r1                  // what is left
    movs    r0, #0
    cbz     r2, 2f
    cmp     r3, r2
    blo     2f
    clz     r12, r2
    clz     r1, r3
    sub     r12, r12, r1
    lsl     r2, r2, r12
    mov     r1, #1
    lsl     r1, r1, r12             // the quotient's bit for this place
1:  cmp     r3, r2
    itt     hs
    subhs   r3, r3, r2
    orrhs   r0, r0, r1
    lsr.w   r2, r2, #1
    lsrs    r1, r1, #1
    bne     1b
2:  mov     r1, r3
    bx      lr

    .globl __rt_sdiv
    .p2align 2
    .thumb_func
__rt_sdiv:
    push    {r3, r4, r5, lr}
    eor     r4, r0, r1              // below 0: the quotient is negative
    mov     r5, r1                  // the remainder has the dividend's sign
    cmp     r0, #0
    it      mi
    rsbmi   r0, r0, #0
    cmp     r1, #0
    it      mi
    rsbmi   r1, r1, #0
    bl      __rt_udiv
    cmp     r4, #0
    it      mi
    rsbmi   r0, r0, #0
    cmp     r5, #0
    it      mi
    rsbmi   r1, r1, #0
    pop     {r3, r4, r5, pc}
