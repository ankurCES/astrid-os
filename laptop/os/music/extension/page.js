"use strict"
// "music play WORDS" opens the page that looks for them, with #play at its end. Then the best hit is pressed, once. Nothing else on the page is touched
const best = { "music.youtube.com": ["ytmusic-card-shelf-renderer yt-button-renderer button", "ytmusic-responsive-list-item-renderer ytmusic-play-button-renderer"],
    "music.apple.com": ['[data-testid="top-search-result"] [data-testid="play-button"]', '[data-testid="play-button"]'] }[location.hostname]
if (location.hash === "#play") {
    history.replaceState(null, "", location.pathname + location.search)        // or going back would play it again
    // The best hit stands on top, and not every search has one. A page can show its buttons before it listens to them, so an Apple one is pressed again until it shows something else
    let n = 0, hit, at = 0; const look = setInterval(() => {
        if (++n > 100 || at && (hit.querySelector('[iconstate="play"]') === null || !hit.isConnected)) return clearInterval(look)
        if (at ? n < at + 12 : !(hit = document.querySelector(best[0]) ?? (n > 12 ? document.querySelector(best[1]) : null))) return
        at = n; hit.click()
    }, 250)
}
