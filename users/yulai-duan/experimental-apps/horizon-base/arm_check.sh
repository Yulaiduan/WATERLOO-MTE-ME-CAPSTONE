#!/bin/sh
# sh arm_check.sh [arm-none-eabi-prefix]. Compile an unlinked object and check undefined symbols.
# No HAL, flashing, peripherals or real-time measurements.
set -eu
cd "$(dirname "$0")"
prefix=${1:-arm-none-eabi}
dir=$(mktemp -d)
trap 'rm -f "$dir/base.o" "$dir/base.su"; rmdir "$dir"' EXIT
"$prefix-gcc" -std=c11 -Os -ffreestanding -mcpu=cortex-m33 -mthumb -mfpu=fpv5-sp-d16 -mfloat-abi=hard -fstack-usage -Wall -Wextra -Werror -c base.c -o "$dir/base.o"
"$prefix-gcc" -dumpfullversion
"$prefix-size" "$dir/base.o" | sed 's|[^[:space:]]*/base.o|base.o|'
"$prefix-nm" -u "$dir/base.o"
cat "$dir/base.su"
