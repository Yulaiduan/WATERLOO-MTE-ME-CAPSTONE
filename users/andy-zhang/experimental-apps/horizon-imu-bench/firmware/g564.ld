ENTRY(reset)
MEMORY {
  ROM (rx) : ORIGIN = 0x08000000, LENGTH = 512K
  RAM (rw) : ORIGIN = 0x20000000, LENGTH = 112K
}
SECTIONS {
  .vectors : { KEEP(*(.vectors)) } > ROM
  .text : { *(.text*) *(.rodata*) } > ROM
  .data : { *(.data*) *(.bss*) *(COMMON) } > RAM
  ASSERT(SIZEOF(.data) == 0, "No runtime initializer: use stack locals")
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}
