# Boards, chips and flashing
- What is plugged in: `lsusb`, `dmesg | tail` (root), page Lab, USB.
- ESP32/ESP8266: `esptool --port PORT chip-id`, `flash-id`, `read-flash 0 ALL backup.bin`, `write-flash 0x0 file.bin`. Raspberry Pi Pico: `picotool info -a`, `picotool load file.uf2`. AVR/Arduino: avrdude. STM32: st-info, st-flash, dfu-util. ARM and others: openocd with gdb-multiarch. SPI flash chips: flashrom. Android: adb, fastboot.
- Read out and keep what is on a chip (in /astrid/lab) before writing to it, and compare after writing.
- Logic analysers: `sigrok-cli --scan`, then for example `sigrok-cli -d fx2lafw --config samplerate=1m --samples 1m -P uart:rx=D0:baudrate=115200`.
- I2C: `i2cdetect -y 1` finds addresses. Bus 1 is on the uConsole's expansion pins. Bus 0 and the chip at 0x34 belong to this machine's own power supply: never write there.
- Pins: `pinctrl get`, `pinctrl set N op dh`. Taken by the uConsole itself, never touch: 2 to 14 (screen, power, bus), 15 and 24 (mobile module), 28 to 45.
- USB radio receivers: `rtl_test -t`, `rtl_433`, `rtl_fm`, `rtl_power`. They only listen.
