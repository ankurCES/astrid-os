"use strict"
// Tabs, downloads and pages for the Line and for Astrid. host.py asks, and nobody else: Firefox starts it and ends it with itself
const { yours, YOURS, flat } = astrid
class No extends Error {}
// Our settings once gave Firefox its own dark theme, and it keeps what it has. So once, it goes to the one that follows the desktop
if (!localStorage.follows) { localStorage.follows = 1; browser.management.get("firefox-compact-dark@mozilla.org").then(t => t.enabled && browser.management.setEnabled("default-theme@mozilla.org", true)).catch(() => {}) }
const host = u => { try { return new URL(u).hostname } catch { return "" } }, pause = ms => new Promise(r => setTimeout(r, ms))
const tab = async n => browser.tabs.get(n).catch(() => { throw new No("That tab is not open any more") })
let hers        // the tab that she opened last, where the next page goes too

async function page(n, ...what) {
    const t = await tab(n)
    if (yours(host(t.url))) throw new No(YOURS)
    if (!/^https?:/.test(t.url)) throw new No(/^about:(blank|newtab|home)$/.test(t.url) ? "No page is open there" : "Pages of Firefox itself and files are not read")
    if (t.discarded) throw new No("That page is not loaded. First: web show " + n)
    const now = { runAt: "document_start" }        // nothing here waits for a picture that never comes
    const [r] = await browser.tabs.executeScript(n, { file: "page.js", ...now }).then(() => browser.tabs.executeScript(n, { code: `astrid(...${JSON.stringify(what)})`, ...now })).catch(() => [])
    if (!r) throw new No(t.status === "loading" ? "The page is not here yet. It may ask the person for a name and a password in a small window of its own" : `That is no page that can be read. Firefox calls it: ${flat(t.title) || host(t.url)}`)        // an error, or a file that Firefox shows with a part of its own
    if (r.error) throw new No(r.error)
    return r
}
// Whether the next page can go where the last one of hers is: it shows what she left there, and the person has done nothing in it
async function free(n) {
    const t = await browser.tabs.get(n).catch(() => null); if (!t || !/^https?:/.test(t.url)) return false
    const [r] = await browser.tabs.executeScript(n, { code: "globalThis.astrid?.('hers') ?? {}", runAt: "document_start" }).catch(() => [{ yes: true }]); return !!r?.yes        // a page that never came has nothing to lose
}
// Until the tab has loaded and stands still. A page that asks something first, or never ends, is left as it is
async function settled(n) {
    await pause(250)
    for (let i = 0; i < 75 && (await tab(n)).status !== "complete"; i++) await pause(200)
    await Promise.race([page(n, "quiet").catch(() => {}), pause(3000)])
}
const at = stamp => Number(stamp.split(".")[0]), rest = stamp => stamp.slice(stamp.indexOf(".") + 1)        // a stamp names the tab first

const front = async () => (await browser.tabs.query({ active: true, lastFocusedWindow: true }))[0]?.id        // each window has a tab in front, and says that it was used just now

// For desk, about the window with the keyboard. A private one is none that this knows, and then the last one is not in front
async function here(...what) {
    let w; for (let i = 0; i < 8 && !(w = await browser.windows.getLastFocused({ populate: true })).focused; i++) await pause(40)
    const t = w.focused && w.tabs.find(t => t.active); if (!t) throw new No("Not in front")
    return { ...await page(t.id, ...what), host: host(t.url) }
}

const words = {
    at: ({ x, y, scale }) => here("at", x, y, scale), keys: ({ letter }) => here("keys", letter),
    async tabs() {
        const f = await front(), l = (await browser.tabs.query({})).sort((a, b) => (b.id === f) - (a.id === f) || b.lastAccessed - a.lastAccessed)
        return { tabs: l.map(t => ({ n: t.id, title: yours(host(t.url)) ? "Google, yours alone" : flat(t.title) || host(t.url), host: host(t.url), front: t.id === f })) }
    },
    async show({ n }) { if (n === hers) hers = undefined; const t = await browser.tabs.update((await tab(n)).id, { active: true }); await browser.windows.update(t.windowId, { focused: true }); return {} },
    // Beside the person's work: a window of hers, and later the same one again, as long as the person has not made it theirs. host.py says when a new one may come
    async open({ url, fresh }) {
        let u; try { u = new URL(url) } catch { throw new No("That is no address") }
        if (!/^https?:$/.test(u.protocol) || u.username || u.password) throw new No("Only pages of the web")
        if (yours(u.hostname)) throw new No(YOURS)
        if (!fresh && !(hers !== undefined && await free(hers))) return { fresh: true }
        hers = fresh ? (await browser.windows.create({ url: u.href, focused: false })).tabs[0].id : (await browser.tabs.update(hers, { url: u.href, active: true })).id
        await settled(hers); return { n: hers }
    },
    async look({ tab: n }) {
        n ??= await front()
        if (n === undefined) throw new No("No page is open")
        const r = await page(n, "look"); return { ...r, stamp: n + "." + r.stamp }
    },
    // Words before the title of its window, so that host.py finds it among the windows on the screen
    async mark({ n, words }) { await browser.windows.update((await tab(n)).windowId, { titlePreface: words }); return {} },
    async aim({ n, stamp }) { await browser.tabs.update((await tab(at(stamp))).id, { active: true }); return page(at(stamp), "aim", n, rest(stamp)) },
    async click({ n, stamp }) {
        const t = at(stamp), { go } = await page(t, "click", n, rest(stamp)); if (go) await browser.tabs.update(t, { url: go }); await settled(t)
        if ((await page(t, "blocked").catch(() => ({}))).yes) throw new No("This wants a new window. That one is for you to press")
        return { ok: true }
    },
    async type({ n, words, stamp }) { await page(at(stamp), "type", n, rest(stamp), words); await settled(at(stamp)); return { ok: true } }
}

let port, fell = 0
function connect() {
    port = browser.runtime.connectNative("astrid_web")
    port.onMessage.addListener(async ({ id, ...m }) => {
        let r; try { r = await words[m.do](m) } catch (e) { r = { error: e instanceof No ? e.message : "This page cannot be read from here" } }
        port.postMessage({ id, ...r })
    })
    port.onDisconnect.addListener(() => { if (++fell < 5) setTimeout(connect, 5000 * fell) })        // without its other half Firefox is just Firefox
}
connect()
// A download that is there, and one that broke off
browser.downloads.onChanged.addListener(async d => {
    if (!d.state || d.state.current === "in_progress") return
    const [x] = await browser.downloads.search({ id: d.id }); if (x && x.error !== "USER_CANCELED") port.postMessage({ [d.state.current === "complete" ? "loaded" : "broken"]: { file: x.filename, from: host(x.referrer) || host(x.url) } })
})
