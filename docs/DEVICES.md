# Other devices on the deck

Anything that listens like the phone can hand its data to Astrid Deck over a USB serial port. The deck needs nothing new for it: `deck/gear.py` speaks to every device in the same way. The first two are the [Cardputer](../README.md#cardputer) and the [CardputerZero](../README.md#cardputerzero). The [uConsole](../README.md#uconsole) cannot be a USB device; it hands its data over through your private GitHub repository, on a branch of its own.

## How the deck finds it

The port's serial number starts with `ASTRID`, so that macOS calls it `/dev/cu.usbmodemASTRID…`. The deck opens no other port. Speed and parity do not matter.

## What they say

The deck asks with one line, the device answers. Lines end with `\n`, text is UTF-8. A device says nothing unasked.

| The deck says | The device answers |
| --- | --- |
| `astrid?` | One line of JSON: what it is and what it sees now (below). Asked every two seconds |
| `clock 1798329600 -21600` | `ok`. Seconds since 1970, then the difference of local time in seconds |
| `list` | `file 3242 Drives/drive-2026-12-26-23-49-48.csv` for each file, size first, then `end` |
| `get 65536 Drives/…csv` | From that byte on: `data 65536`, a line end, so many bytes, then `sum 1a2b3c4d`, their CRC-32. 64 KB at most, `data 0` at the end |
| `got 3242 Drives/…csv` | `kept`, or `gone` when it was short of space and removed the file. The deck says this only when it has all of it |
| Anything else | `what?` |

The state needs `"astrid":1`, `kind`, `name` and `id` (letters, digits, `-`). The rest is shown when it is there:

```json
{"astrid":1,"kind":"cardputer","name":"Cardputer","id":"01AB","version":"1.0","battery":87,"fix":true,"satellites":14,"networks":31,"bluetooth":76,"mesh":3,"driving":231,"miles":2.4,"alert":"Flipper Zero nearby"}
```

## What the files look like

The same as the phone's, so nothing has to know who wrote them. Files only grow; the deck fetches what is new and merges lines when two devices write a file of the same name.

The exception are pictures: `Pictures/photo-1798329600.jpg` and `Pictures/video-1798329600.mp4`, named after the second they were taken. The deck fetches them last, whole, and goes on where it was cut off. `Photos/photos.csv` says when and where they were taken.

| File | Holds |
| --- | --- |
| `Drives/drive-<UTC time>.csv` | Wi-Fi in WiGLE's format 1.4. Leave out names with `_nomap` or `_optout`, and hotspots people carry |
| `Sound/sound-map.csv` | `time,latitude,longitude,decibels,loudest,seconds,sound`, one line for each stay in one spot |
| `Memory/<day>.jsonl` | One moment in each line: `t`, `kind`, `title`, `at`, and lists of `networks`, `devices`, `mesh`, `satellites`. `within` beside `at` means that the place is a guess from the networks around, good to that many metres; it is then not used for the way you went. No Bluetooth addresses; devices without a name only counted by kind |

The rule for every device is the project's: it only listens, joins nothing, and keeps no contents and no recordings. What its owner does with it is the exception: a video they start, a message they write on the mesh. Messages stay on the device and are never in `list`.

`python3 deck/gear.py` checks the deck's side against a made-up device, `python3 deck/gear.py now` shows what is plugged in.
