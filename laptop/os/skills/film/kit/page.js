// Runs before everything else in a page: time stands still and moves only when the host says so. Timers, requestAnimationFrame, CSS and web animations, Date, chance and <video> all follow
(() => {
  const real = { later: setTimeout.bind(window), log: console.log.bind(console), frame: requestAnimationFrame.bind(window) }, D = Date, START = 1767225600000
  let now = 0, id = 1, going = false, seed = 7, ended = 0
  const timers = new Map(), frames = new Map(), moves = new Map(), meta = Object.fromEntries((document.querySelector('meta[name=film]')?.content || '').split(/\s+/).filter(Boolean).map(x => x.split('=')))
  performance.now = () => now
  window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(START + now) } static now() { return START + now } }
  Math.random = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296 }
  window.requestAnimationFrame = f => (frames.set(id, f), id++); window.cancelAnimationFrame = i => frames.delete(i)
  const timer = (f, ms, a, every) => { const i = id++; if (!going && !every && !(ms > 50)) real.later(() => typeof f == 'function' ? f(...a) : 0, ms); else timers.set(i, { at: now + Math.max(0, +ms || 0), f, a, every: every && Math.max(1, +ms || 1) }); return i }
  window.setTimeout = (f, ms, ...a) => timer(f, ms, a); window.setInterval = (f, ms, ...a) => timer(f, ms, a, true); window.clearTimeout = window.clearInterval = i => timers.delete(i)
  function pass(to) {        // what a page does by itself, one frame at a time
    for (;;) {
      const next = [...timers].filter(([, t]) => t.at <= to).sort((a, b) => a[1].at - b[1].at)[0]; if (!next) break
      const [i, t] = next; now = Math.max(now, t.at); if (t.every) t.at += t.every; else timers.delete(i)
      if (typeof t.f == 'function') t.f(...t.a)
    }
    now = to; const l = [...frames.values()]; frames.clear(); l.forEach(f => f(now))
  }
  function css() {
    for (const a of document.getAnimations()) if (!moves.has(a) && a.playState != 'paused') { moves.set(a, now); a.pause() }        // one that the page has paused is moved by the page
    for (const [a, from] of moves) {
      const t = now - from, end = a.effect?.getComputedTiming().endTime ?? Infinity
      if (t < end) a.currentTime = t; else if (a.playState != 'finished') a.finish()
    }
  }
  (function hold() { if (!going) { css(); real.frame(hold) } })()        // while the page loads, so that none runs off before the film begins
  const say = m => real.log('\u0001' + JSON.stringify(m))
  const mark = document.createElement('div'); mark.style.cssText = 'all:initial;position:fixed;right:0;bottom:0;width:4px;height:2px;z-index:2147483647;pointer-events:none'
  window.addEventListener('error', e => e.target != window ? e.target.tagName == 'SCRIPT' && say({ wrong: `a script could not be loaded: ${e.target.getAttribute('src') || 'something it imports is missing'}` }) : say({ wrong: `${e.message} (line ${e.lineno})` }), true)
  window.addEventListener('unhandledrejection', e => real.log('\u0001' + JSON.stringify({ wrong: String(e.reason?.stack || e.reason).split('\n').slice(0, 3).join(' ') })))
  window.__reel = {
    end() { ended++ },
    async ready(scripts) {        // the host has put an end() behind each script that may still be waiting for something
      while (ended < scripts) await new Promise(r => real.later(r, 5)); await window.reel?.ready; await document.fonts.ready; await Promise.all([...document.images].map(i => i.decode().catch(() => say({ odd: `a picture can not be shown: ${i.getAttribute('src')}` })))); css()
      const f = window.reel, o = f ? f.about() : {}; say({ film: { seconds: +meta.seconds || 5, fps: +meta.fps || 30, size: meta.size ? meta.size.split('x').map(Number) : [1920, 1080], blur: +meta.blur || 1, cues: window.cues || [], ...o, kit: !!f } })
    },
    async at(ms, n, step) {
      try {
        going = true; if (window.reel) now = ms; else do pass(Math.min(ms, now + step)); while (now < ms)
        css()
        for (const v of document.querySelectorAll('video')) { v.pause(); const t = Math.min(Math.max(0, now / 1000 - (+v.dataset.at || 0)), v.duration || 0); if (Math.abs(v.currentTime - t) > .001) await new Promise(r => { v.addEventListener('seeked', r, { once: true }); v.currentTime = t }) }
        if (window.reel) await window.reel.draw(now / 1000, n)
        mark.style.background = `rgb(${n & 255},${n >> 8 & 255},90)`; mark.isConnected || document.documentElement.append(mark); say({ at: n })
      } catch (e) { say({ wrong: String(e?.stack || e).split('\n').slice(0, 4).join(' ') }); say({ at: -1 }) }
    }
  }
})()
