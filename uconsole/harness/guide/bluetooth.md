# Working out how a Bluetooth device is controlled
1. `bt scan` (lab). Take the device the person means; ask when it is not clear which one is theirs. A phone app that is connected to it keeps it from being found: the app has to be closed.
2. `bt look ADDRESS` lists what it has. Standard services speak for themselves (battery 180f, device information 180a, heart rate 180d, HID 1812). A maker's own service (a long UUID, or ffe0, fff0, ffd5, ae00...) usually has one characteristic to write to and one that notifies.
3. Search the web for the name, the UUIDs and the maker number: many protocols are documented (Home Assistant integrations, GitHub). Prefer a known protocol over guessing.
4. No documentation: `bt listen` on what notifies while the person presses the device's own buttons, one at a time. Compare the bytes; look for a counter, a length, a checksum at the end (sum or xor of what stands before).
5. Then write what you understood, starting with something harmless that can be seen and undone (a light, a query). Never write at random, and never to firmware update services (fe59, 1d14d6ee-..., names with DFU or OTA): that can ruin a device.
6. Some devices need `bt pair` first. Speakers and headphones: `bt pair`, `bt connect`, then they are a sound output (wpctl status, as the person in the terminal).
7. When it works, make buttons of it. The page Lab, Controls shows every file /astrid/lab/controls/NAME.json (lab):
   {"name": "Desk lamp", "about": "one line", "controls": [{"name": "On", "run": "bt write AA:BB:CC:DD:EE:FF 14 7e0004f00001ff00ef"}, {"name": "Off", "run": "..."}]}
   `run` is one shell command, run as lab when its button is pressed. The same works for things on the network (curl, mosquitto_pub) and on serial ports.
8. Write what you learnt to /astrid/notes/NAME.md: address, characteristics, the meaning of the bytes.
