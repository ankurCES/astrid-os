# The mobile module (SIM7600G-H)
- The listening program (astrid.service) switches it on and uses /dev/astrid-at (towers) and /dev/astrid-gnss (satellites). `astrid live` shows both. A third port is free for you: /dev/astrid-modem, also with AT commands, 115200 baud.
- It is there to listen. Without a SIM card it hears towers and satellites. Never dial (ATD), send messages (AT+CMGS), or send anything at all to emergency numbers.
- With a SIM card: `AT+CPIN?` `AT+CSQ` `AT+COPS?` `AT+CGDCONT?`. Going online is not set up yet; the module shows a network card (wwan0, qmi_wwan). Setting that up is a change the person should ask for.
- Satellites need an antenna at the module's GNSS connector and a view of the sky.
- It is switched by pins 24 and 15, and only by astrid.service: `astrid modem 1` or `astrid modem 0` (root).
