# Astrid phone data

What an Astrid phone has collected, backed up by the phone itself. The files are the ones its screens are drawn from, at the same paths, so the phone can bring them back as they are.

Keep this repository private: it holds where the phone has been, and the names and addresses of networks near it. The phone stops uploading if it becomes public.

| Folder | What it is | Format |
| --- | --- | --- |
| `Sound/sound-map.csv` | The sound map. One line for each stay in a place: average and loudest level in decibels, seconds, and the kind of sound. No audio | CSV with a header |
| `Drives/drive-*.csv` | Wardriving logs: Wi-Fi networks and mobile towers, and where they were loudest | WiGLE CSV 1.4 |
| `Memory/YYYY-MM-DD.jsonl` | The memory orb: one line for each moment, with time, place, networks, devices and what was said | JSON lines, times in Unix seconds |
| `Photos/photos.csv` | When and where each picture was taken, its size, which camera, and what the camera recognised (`person 0.82;bowl 0.41`). Not the pictures. An empty place means: look up the time in the drives or the sound map | CSV with a header |
| `Words/words-YYYY-MM-DD.csv` | Single everyday words heard twice or more in a place, and the kind of place its announcements suggest (`place` rows; `confirmed` when a network nearby fits). The count is the total so far. No sound, no sentences, no names | CSV with a header |
| `maps/streets/A_B.map` | Streets, water and parks for the square whose south-west corner is at latitude A × 0.05, longitude B × 0.05. © OpenStreetMap contributors, ODbL | `AMAP1`, then for each way: kind (1 byte), name length (1 byte), name, number of points (2 bytes, little-endian), points (latitude and longitude, 2 bytes each, 0 to 65535 across three squares starting one square to the south-west) |

Files deleted on the phone stay here. No passwords, keys, messages or pictures are backed up.
