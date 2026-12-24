# Offline maps

The phone draws streets, railways, rivers, lakes, parks and place names from its own memory. There are three ways a place gets there.

| Way | Covers | Needs |
| --- | --- | --- |
| **By itself** | Every square of about 3 by 3 miles the phone has been to. Kept for good, and part of your backup | Nothing |
| **The area around you** | 15, 30 or 60 miles, moving with you | Wi-Fi now and then |
| **A state or country** | Whatever file you choose | A computer and the USB cable, once |

## The area around you

Settings, "Offline map", then choose a distance.

| Distance | Squares | Memory, about |
| --- | --- | --- |
| 15 miles | 70 to 90 | 3 MB |
| 30 miles | 270 to 350 | 10 MB |
| 60 miles | 1,100 to 1,400 | 40 MB |

*Between 30 and 47 degrees north; further north there are more. Counted with 30 KB for a square: cities take more, empty land less.*

- It starts at the last place the satellites confirmed, with the nearest squares first.
- It fetches on Wi-Fi only, and only while charging or above 30% battery. One square at a time, because volunteers run the server. It is often busy; then the phone waits ten seconds, and longer each time it is refused. 30 miles can take some hours and 60 miles a day or more, in the background. A file from a computer, below, takes minutes.
- The server learns which area you keep. If you do not want that, copy a state or country instead.
- "Delete the area" removes it. Places you have been to stay.

## A state or country

This uses the desktop app's Python. If it is not there yet: [Desktop app](../README.md#desktop-app).

1. Open [download.geofabrik.de](https://download.geofabrik.de), choose your region and download two files: the map (`colorado-latest.osm.pbf`) and its border (`colorado.poly`). Put them in the same folder.
2. Connect the phone by USB and run:

   ```bash
   deck/.venv/bin/python deck/region.py ~/Downloads/colorado-latest.osm.pbf --phone
   ```

If the cable or the phone stops in between, run it again: it carries on where it was. Without `--phone` the squares are only written to `build/maps/area`, where the desktop app finds them for [WiGLE surveys](DECK.md#wigle-surveys).

**Neighbouring states:** squares that a border cuts through are left out, because half of them would be missing. The phone fetches those by itself when it gets there. To have them now, name both files in one command; what one lacks, the other brings.

**On Linux** `--phone` does not find the phone. Run it without, give the phone's USB network port the address `172.16.42.2/24`, then:

```bash
tar -C build/maps/area -cf - . | ssh root@172.16.42.1 'mkdir -p /var/vault/maps/area && tar -C /var/vault/maps/area -xf -'
```

**How large a region?** Tested with Liechtenstein (a 3 MB file, 2 seconds). The whole region is held in memory while it is worked on, so take a state rather than a continent.

## Licence

The map is © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the ODbL. Name the source if you publish a picture with it.
