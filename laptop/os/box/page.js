// Our end of the page, in a world of its own: the page can neither see nor change what is here, and does not know the token that our words begin with
(() => {
    const D = document, given = {}, pictures = {}, later = {}, tell = (what, more = "") => console.log(`TOKEN${what} ${more}`)
    let touched = false, held = false, over = 0, was = 0, hand = 0, png = ""
    // ---- in: what the statements give. A picture waits until the page's script listens for its load, and a newer one until the person takes it, if something was done to the first
    const put = e => {
        const n = e.dataset.from; if (!(n in given) && !(n in pictures)) return
        if (e.tagName !== "IMG") { const t = String(given[n] ?? "–"); if (e.textContent !== t) e.textContent = t }
        else if (D.readyState !== "loading" && pictures[n] && e.src !== pictures[n]) e.src = pictures[n]
    }
    const all = () => D.querySelectorAll("[data-from]").forEach(put)
    const show = (n, url) => { if (pictures[n]) URL.revokeObjectURL(pictures[n]); pictures[n] = url; all() }
    gives = o => { Object.assign(given, o); all() }
    file = (n, data) => { const url = URL.createObjectURL(new Blob([Uint8Array.fromBase64(data)], { type: /^PD|^PHN2/.test(data) ? "image/svg+xml" : "" })); if (touched && pictures[n]) { later[n] = url; tell("newer") } else show(n, url) }
    take = () => { touched = false; for (const n in later) { show(n, later[n]); delete later[n] } }
    // ---- out: a real press, a real Ctrl+C, the height, and that the state is another. What is large is fetched, the canvas a megabyte at a time, as each step of its way would hold all of a photo
    shot = () => { try { png = D.querySelector("canvas")?.toDataURL("image/png").slice(22) ?? "" } catch { png = "" } }
    part = at => png.slice(at, at + 1048576) || (png = "")
    state = () => D.documentElement.dataset.keep ?? ""
    // Something was done in it. A moment later it is said whether the page keeps a state, or that would be lost with it
    const touch = () => { touched = true; hand ||= setTimeout(() => { hand = 0; tell("loose", "keep" in D.documentElement.dataset ? "" : 1) }, 1000) }
    addEventListener("click", e => { const b = e.target.closest?.("[data-do]"); if (e.isTrusted && b && !(held && !e.detail)) { hand = clearTimeout(hand); tell("do", b.dataset.do.slice(0, 64)) } }, true)
    addEventListener("keydown", e => { held = e.repeat; if (e.isTrusted) touch(); if (e.isTrusted && e.ctrlKey && e.code === "KeyC") tell("copy") }, true)
    addEventListener("pointerdown", e => { if (e.isTrusted) touch() }, true)
    addEventListener("error", e => { const n = e.target.dataset?.from; if (n in pictures) tell("odd", n) }, true)
    const size = () => {
        const h = Math.ceil(Math.max(D.documentElement.offsetHeight, ...[...D.body.children].map(e => e.getBoundingClientRect().bottom + scrollY))), i = innerHeight
        D.documentElement.style.overflow = D.documentElement.scrollHeight - i > 2 ? "" : "hidden"        // at 150 percent a page that fills its window is a part of a point higher: no two scroll bars for that
        if (h - i === over && h > i && i !== was) return        // a page that is always a little higher than its window would grow for ever
        over = h - i; was = i; tell("size", h)
    }
    let soon; const wait = () => { clearTimeout(soon); soon = setTimeout(size, 50) }
    addEventListener("DOMContentLoaded", () => {
        tell("ready"); all(); new ResizeObserver(wait).observe(D.documentElement); new MutationObserver(all).observe(D, { childList: true, subtree: true })
        let due = 0; new MutationObserver(() => { due ||= setTimeout(() => { due = 0; tell("keep") }, 1500) }).observe(D.documentElement, { attributeFilter: ["data-keep"] })
    })
    addEventListener("load", wait)
})()
