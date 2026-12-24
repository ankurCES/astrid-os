# Gate G5 — camera (2026-12-19)

## Result: PASS (rear sensor raw capture on mainline 6.11.3-sdm670)

- Driver: `qcom-camss` registered (media0, video0..11 + Venus video12/13). Sensors bound:
  - **imx363 3-001a** (rear, 4 lanes, 4032×3024 SBGGR10_1X10) → msm_csiphy0
  - **imx355 4-001a** (front) → msm_csiphy1
- Topology (rear): imx363:0 → msm_csiphy0:0/1 → msm_csid0:0/1 → msm_vfe0_rdi0:0 → msm_vfe0_video0
  (`/dev/video0`, V4L2 capture multi-planar, formats incl. `pBAA` SBGGR10P, `BA81`, UYVY).
- Working sequence (tools: Alpine `v4l2-ctl`, `media-ctl` + musl libs libv4l2/libudev/
  libstdc++/libjson-c/libjpeg/libucontext copied into initramfs):
```
media-ctl -d /dev/media0 -l '"msm_csiphy0":1 -> "msm_csid0":0 [1]'
media-ctl -d /dev/media0 -l '"msm_csid0":1 -> "msm_vfe0_rdi0":0 [1]'
F='[fmt:SBGGR10_1X10/4032x3024]'
for e in '"imx363 3-001a":0' '"msm_csiphy0":0' '"msm_csiphy0":1' '"msm_csid0":0' \
         '"msm_csid0":1' '"msm_vfe0_rdi0":0'; do media-ctl -d /dev/media0 -V "$e $F"; done
v4l2-ctl -d /dev/video0 --set-fmt-video=width=4032,height=3024,pixelformat=pBAA \
  --stream-mmap --stream-count=1 --stream-to=/run/frame.raw
```
- First attempt failed `Failed to start media pipeline: -32` because subdev formats still
  defaulted to 1920×1080 UYVY — set the same SBGGR10 format on every pad in the chain.
- Captured `/run/frame.raw` = **15,240,960 bytes** (4032×3024 × 10-bit Bayer); gzip of the
  frame = 6,806,628 bytes (45 % compressible → real scene data, not black); byte values
  sampled vary (10–250 range across bytes).
- No ISP/3A: raw Bayer only, as planned (downstream CamX unavailable on mainline). Needs
  libcamera/softISP later for viewable images; fine as a vision sensor input.
- Front sensor (imx355) bound but not exercised yet.

## Front camera (imx355) — PASS

Pipeline (separate VFE from the rear chain, no conflict):
`imx355 4-001a` (SRGGB10_1X10 3280×2464) → msm_csiphy1 → msm_csid1 → msm_vfe1_rdi0 → msm_vfe1_video0 = `/dev/video4`.
```
media-ctl -d /dev/media0 -l '"msm_csiphy1":1 -> "msm_csid1":0 [1]'
media-ctl -d /dev/media0 -l '"msm_csid1":1 -> "msm_vfe1_rdi0":0 [1]'
F='[fmt:SRGGB10_1X10/3280x2464]'   # on imx355:0, csiphy1:0/1, csid1:0/1, vfe1_rdi0:0
v4l2-ctl -d /dev/video4 --set-fmt-video=width=3280,height=2464,pixelformat=pRAA \
  --stream-mmap --stream-count=1 --stream-to=/run/front.raw
```
- Captured 10,131,968 bytes (stride-padded raw 10-bit RGGB); gzip 2,518,325 bytes (~25 %
  reducible → real scene data). Front camera PASS as raw sensor.
