# Serial consoles
- Ports: `ls -l /dev/serial/by-id/`. /dev/ttyUSB* with the vendor 1e0e are this machine's own mobile module: leave them alone.
- The person can open a port by hand on the page Lab, Serial. A port can be used by one program at a time.
- Finding the speed: 115200, 9600, 57600, 38400, 1500000 (Rockchip), 74880 (ESP8266 at start). The right one gives readable text. In Python: `import serial; s = serial.Serial(port, 115200, timeout=2)`.
- Talking to a console from here, for example: python3 with pyserial, write a line, read until the prompt comes back. Read first; a login prompt is for the person to answer.
- Boot loaders (U-Boot, CFE) stop on a key in the first seconds: start reading and sending the key before the board gets its power.
- Voltage: the uConsole's own pins are 3.3 V. 5 V boards need a level shifter.
