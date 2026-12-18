# Build the Uno/Nano bridge firmware (needs avr-gcc + avr-libc).   make        -> bridge_uno.hex
MCU = atmega328p
CFLAGS = -mmcu=$(MCU) -DF_CPU=16000000UL -Os -Wall -Wextra -ffunction-sections -fdata-sections -std=gnu99
all: bridge_uno.hex
bridge_uno.elf: main.c ../common/bridge_proto.c ../common/bridge_proto.h
	avr-gcc $(CFLAGS) -Wl,--gc-sections -o $@ main.c ../common/bridge_proto.c
bridge_uno.hex: bridge_uno.elf
	avr-objcopy -O ihex -R .eeprom $< $@
	avr-size --format=avr --mcu=$(MCU) $<
clean:
	rm -f *.elf *.hex
