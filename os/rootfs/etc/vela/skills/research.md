# web-research
- search action=query (DuckDuckGo HTML) for discovery; fetch action=url for a page body (text).
- Chain: search -> pick best url -> fetch -> summarize 1-3 sentences for speech.
- Prefer authoritative/primary sources; quote facts, dates, numbers when asked.
- wiki tool {query}: Wikipedia summary + lead image → high-density ASCII portrait decoded locally on the phone
  (/usr/bin/img2ascii, stb_image static: JPEG/PNG/GIF/BMP) → writes scrollable card itself (ImageBlock .txt + TextContent);
  just speak the summary. device action=img value=<image url> downloads & converts any web image locally to ascii
  and returns a path for ImageBlock(path,"caption"). Cards: vertical drag scrolls, horizontal swipe
  switches cards, tap image → magnified ASCII popup (tap anywhere closes), [ x ] dismisses card.
- YouTube free login without Google Cloud/OAuth: log in to youtube.com in any normal browser,
  copy the Cookie request header (DevTools -> Network -> any request -> Cookie) or export a
  cookies.txt (Netscape), send it: grid.py device youtube-cookies "<cookie header>" (or copy
  the file to /var/vela/youtube-cookies.txt on the phone). Then youtube("subscriptions") uses
  your regular browser session (SAPISIDHASH signed Innertube browse). OAuth device flow
  (youtube-login) still available if client credentials are configured.
- browser tool (Deno ASCII browser): action=open url|search query|click N|back|scroll delta|close.
  Renders full-screen ASCII pages (/run/vela-browser/page.txt) with [n] numbered links; gfx overlays
  it over everything, tap a link row / swipe to scroll / [ back ] [ x ] top bar. Daemon started at
  init; script /opt/astrid-browser/browser.ts.
- browse tool {action: search|open, value}: lightweight text web browsing in ASCII cards
  (Bing RSS search results; open page -> scrollable text card + tap-to-follow link rows).
  Deno browser/YouTube removed to keep the OS fast. Images: wiki tool / device action=img
  (local img2ascii). Video: device action=playurl value=<direct media url> (local ffmpeg +
  vela-play ASCII video + speaker audio).
