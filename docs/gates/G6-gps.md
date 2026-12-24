# G6 — GPS (GNSS)

Hardware: Pixel 3a GNSS runs on the modem and is exposed as the QMI **LOC** service
(service id 0x10) over **QRTR** (`/dev/qrtr-tun`, AF_QIPCRTR=42).

Implemented `vela-loc` (vela-rs/vela-loc, std-only Rust):
1. QRTR name lookup: `QRTR_TYPE_NEW_LOOKUP` (10) to `QRTR_PORT_CTRL` (0xfffffffe) on the
   local node, service 16 → NEW_SERVER reply (node 0, port 75 on this device).
2. QMI service framing over QRTR (no QMUX header): `[flags][txn u16][msg u16][tlv_len u16][TLVs]`;
   request flags 0x00, response 0x02, indication 0x04.
3. Sequence: Set Operation Mode (0x004A, TLV 0x01 = 4 STANDALONE, fallback 1 DEFAULT);
   Register Events (0x0021, u64 mask position|engine-state|session-state);
   Inject UTC Time (0x0038, 0x01 u64 ms, 0x02 uncertainty 10 s, 0x10 source 3 external);
   Start (0x0022, session 1, recurrence periodic, intermediate reports, 2000 ms interval).
4. Position Report indications (0x0024): status TLV 0x01 (0 success, 1 in-progress),
   lat 0x10 f64 LE, lon 0x11 f64 LE, uncertainty 0x12 f32, speed 0x18, altitude 0x1A/0x1B,
   heading 0x20, UTC ms 0x25, fix count 0x2B, sats used 0x2C (u16 array).
   On status 0 → `/run/vela-location.json` {lat, lon, alt, acc, speed, heading, sats,
   fix_count, ts_ms, updated_ms}. While searching → {"status":"searching"}.
5. Inject Time Request indications (0x0028) answered with current UTC.

Verified live on device: LOC service discovered, mode set, engine state ON, periodic
position reports flowing (`status 1 in-progress`). Cold TTFF requires sky view (GNSS
antenna); takes ~30–120 s outdoors.

Harness: `device action=location` returns the JSON; skill control.md documents it.
Init starts vela-loc 25 s after boot, restarts on exit.
