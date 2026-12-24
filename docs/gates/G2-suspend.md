# Gate G2 — suspend / standby power (2026-12-19)

## Result: suspend works, but only **s2idle** (no deep suspend)

- `/sys/power/mem_sleep` exposes only `[s2idle]`; writing `deep` → `EINVAL`. PSCI v1.1 is
  present but the bootloader firmware does not expose SYSTEM_SUSPEND, so sdm670 on mainline
  has no SoC power-collapse suspend. Standby must be built on s2idle.
- `echo mem > /sys/power/state` → `PM: suspend entry (s2idle)`, RTC alarm (`rtc0/wakealarm`)
  wakes it, `PM: suspend exit`. **36 suspend cycles, 36 success, 0 failure** across tests.
- Wake overhead: 15 cycles × 55 s sleep took 842 s wall → **~1.1 s per sleep/wake cycle**
  (includes RTC alarm set, resume, and script logging).
- USB gadget (ACM/NCM) disconnects on suspend and re-enumerates on resume.
- Wi-Fi: `wlan0: deauthenticating … by local choice (DEAUTH_LEAVING)` at suspend; no WoWLAN.
  After resume wlan0 is down; a reconnect (wpa_supplicant) is needed (planned).
- FastRPC/hexagonrpcd must be stopped before suspend (pmOS known issue; we moved the binary
  aside before the test). Need a clean suspend hook later.

## Power estimate (rough — gauge is coarse)
- `qcom-battery` only exposes `capacity` (% integer), `voltage_now`, `current_now`.
  No coulomb counter (`charge_now`/`charge_counter` absent). PMIC hwmon has only
  curr/volt/temp.
- Test 1: 15 × 55 s s2idle unplugged (~14 min): capacity 93 → 93 %, voltage 4.364 → 4.233 V.
- Test 2: 20 × 30 s s2idle unplugged (~10 min), per-cycle log: capacity stayed 93 % every
  cycle; wake-time voltage oscillated 4.20–4.27 V with no monotonic decay
  (load-dependent IR drop / gauge noise), current after wake 53–216 mA (awake load).
- Overall across both unplugged windows (≈25 min suspended + short awake gaps) capacity
  went 93 → 92 % (≤ 30 mAh) → **standby draw on the order of tens of mA (≈0.1–0.2 W)**,
  upper bound ~100–150 mA. Needs a 1 h+ test or charge_counter for a firm number.
- For comparison: awake idle in this initramfs reads 50–200 mA. s2idle is not free, but it
  is roughly an order of magnitude below active use. On a 3000 mAh cell, 50 mA ≈ 16 h
  standby; 150 mA ≈ 5–6 h.

## Consequences for the plan
- No true deep sleep on mainline for sargo: the assistant OS must design for s2idle standby
  (screen-off = s2idle with minimal woken peripherals: stop sensors FastRPC, deauth Wi-Fi,
  suspend modem where possible, keep wake sources to power key + RTC + a few IRQs).
- The 150–300 mW always-listen budget from the plan is *not* available on top of this;
  hardware-gated wake remains mandatory.
