# Camera & vision
- tool camera(camera=rear|front): vela-cam captures raw Bayer (IMX363 4032x3024 SBGGR10 pBAA
  on /dev/video0; front IMX355 3280x2464 pRAA on /dev/video4 via media-ctl/v4l2-ctl), saves
  /var/vela/Pictures/cam-<ts>.bmp (320x240) + /var/vela/img/cam-<ts>.txt ASCII; runs local
  SmolVLM-256M (llama-mtmd-cli -m smolvlm.gguf --mmproj smolvlm-mmproj.gguf --image bmp,
  ~10-15 s, offline) and writes the card with the description + ASCII image (tap to magnify).
- device action=vision analyzes the latest cam bmp; device action=img converts any web image
  locally (img2ascii: jpeg/png/gif/bmp) for cards.
