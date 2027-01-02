/* =============================================================================
 * URTC-SMART-RACK Firmware - Minimal linker script: STM32G4_MINIMAL.ld
 * Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
 * GPL-3.0-or-later - see LICENSE
 * =============================================================================
 * PLACEHOLDER memory map - there is no real PCB/schematic for
 * URTC-SMART-RACK yet (see hardware/ and firmware_common.h's own header
 * comment), so the exact STM32G4 part number, and therefore its real
 * FLASH/RAM sizes, is unknown. The sizes below (128K FLASH / 32K RAM) are
 * the smallest a mainstream STM32G4 part (e.g. STM32G431) ships with -
 * a conservative floor this minimal image comfortably fits inside, safe to
 * link and boot into main() on real STM32G4 silicon, but NOT to be trusted
 * as this board's real flash budget once a specific part is chosen and its
 * real datasheet linker script (mirroring URTC's own
 * src/F303-master/STM32F303CCTx_APP.ld) replaces this file.
 *
 * The first 32K of the flash are reserved for the URTC bootloader: the same
 * region the main URTC board gives it (28K of code and two 2K metadata pages,
 * see URTC's own src/common/urtc_flash_layout.h), so the application starts at
 * 0x08008000 there and here, and has the remaining 96K. This board has no
 * bootloader yet and no second slot for an update is reserved. Without
 * something at 0x08000000 that jumps to it, the image does not start. The
 * reset handler points the vector table at the image (SCB VTOR). Nothing of
 * this has been tried on a board.
 */

MEMORY
{
    BOOT  (rx)  : ORIGIN = 0x08000000, LENGTH = 32K
    FLASH (rx)  : ORIGIN = 0x08008000, LENGTH = 96K
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 32K
}

/* Top of RAM - Reset_Handler's initial stack pointer (startup_stm32g4_minimal.c). */
_estack = ORIGIN(RAM) + LENGTH(RAM);

SECTIONS
{
    .isr_vector :
    {
        . = ALIGN(4);
        KEEP(*(.isr_vector))
        . = ALIGN(4);
    } > FLASH

    /* The firmware version word (main.c, g_firmware_version_code): kept by the
     * linker and placed right after the vector table, at a fixed place. */
    .fw_version :
    {
        . = ALIGN(4);
        KEEP(*(.fw_version))
        . = ALIGN(4);
    } > FLASH

    .text :
    {
        . = ALIGN(4);
        *(.text)
        *(.text*)
        *(.rodata)
        *(.rodata*)
        . = ALIGN(4);
    } > FLASH

    /* Load address in FLASH for the initialized-data image Reset_Handler
     * copies into RAM at startup (_sidata..). */
    _sidata = LOADADDR(.data);

    .data :
    {
        . = ALIGN(4);
        _sdata = .;
        *(.data)
        *(.data*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT> FLASH

    .bss :
    {
        . = ALIGN(4);
        _sbss = .;
        *(.bss)
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* RAM that start-up neither initializes nor clears: the record of the last
     * hard fault (startup_stm32g4_minimal.c) survives a reset here. */
    .noinit (NOLOAD) :
    {
        . = ALIGN(4);
        *(.noinit)
        *(.noinit*)
        . = ALIGN(4);
    } > RAM

    /DISCARD/ :
    {
        *(.ARM.attributes)
        *(.comment)
    }
}
