import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import Quickshell.Services.SystemTray
import "hits.js" as H

// Rows that others give. From the clerk of the sheets: names, asked for when the Line opens and kept, the words of the sheet in front, and what it finds while one types.
// Then what came just now, what plays, and programs that run without a window. However long any of them takes, the Line is there and does what it shows
Item {
    id: d
    property bool open: false; property string text: ""; property real since: 0      // when the Line opened
    signal opens(name: string); signal root(action: string, args: var); signal write(text: string); signal finished()
    readonly property string home: Quickshell.env("HOME")

    // ---- what a row of the clerk does. Only addresses of these kinds do anything, whatever its name says
    property string going: ""      // it was handed on, and the answer is a question or a sentence
    Timer { id: long; interval: 10000; onTriggered: d.going = "" }
    function go(h, text) {
        const at = h.at ?? "", kind = at.match(/^[a-z]*:/)?.[0] ?? "", what = at.slice(kind.length), itself = words.some(x => x.word === h.word && x.at === at), ask = (action, args) => { if (going) return; going = h.key; long.restart(); root(action, args) }
        if (h.word) News.sent = Date.now()
        if (h.word) Keeper.sheet(Object.assign({ do: "word", word: h.word, ids: h.ids ?? [] }, at ? { at } : {}, text ? { text } : {}), r => { const wants = r.error && !text && asks(h); if (r.error || r.says && !itself) Keeper.said(H.flat(r.error || r.says), !!r.error && !wants); else if (text) Keeper.said("", false); if (wants) write(h.name.slice(0, -1).trim() + " "); else if (asks(h)) finished(); if (/^(not-)?yours$/.test(h.word) && !("error" in r)) News.drop(h.key) }, 130000)      // it can lead to a question. What the sheet in front did it says itself
        else if (kind === "arch:") ask("install", { names: [what] })
        else if (kind === "flathub:") ask("app", { id: what })
        else if (kind === "update:") ask("update", {})
        else if (kind === "remove:") /^[A-Za-z][\w-]*(\.[\w-]+){2,}$/.test(what) ? ask("app-remove", { id: what }) : ask("remove", { names: [what] })
        else if (/^https?:$/.test(kind)) { d.opens(H.flat(h.name)); Niri.spawn(["firefox", at]) }
        else if (kind === "card:") Niri.spawn(["/usr/lib/astrid/line", "card", what])
        else if (/^world:(show\/|$)/.test(at)) Niri.spawn(["/usr/lib/astrid/line", "world", at.slice(11)].filter(Boolean))      // the picture is a program of its own, and the Line has the one door to it
        else if (/^\/.*#$/.test(at)) Core.project(at.slice(0, -1))
        else sheet(at, H.flat(h.name))
    }
    function sheet(at, name) { d.opens(name); Keeper.sheet({ do: "open", at }, r => { if (r.error) { d.opens(""); Keeper.said(H.flat(r.error), true) } }, 21000) }

    // One row, if it is one. A row that leads nowhere is a sentence
    function row(h) {
        const text = t => typeof t === "string" ? H.flat(t).slice(0, 300) : "", list = l => (Array.isArray(l) ? l : []).filter(t => typeof t === "string")
        if (!text(h?.key) || !text(h.name)) return null
        const own = text(h.name), at = list([h.at])[0] ?? "", word = text(h.word), tab = at.startsWith("tab:"), x = { key: h.key, name: own, at, word, ids: list(h.ids) }, away = /^(arch|flathub|update|remove):/.test(at) && !word
        const from = tab ? "Firefox: " : /^mail:./.test(h.key) ? "Mail: " : "", name = from + own      // a page and a sender call themselves what they like
        return { key: (word ? "word:" : at ? "at:" : "none:") + (at && !word ? at : h.key), at, word, ids: x.ids, name, note: away && going === h.key ? "One moment" : text(h.note), names: [H.fold(own)].concat(from ? H.fold(name) : []), others: list(h.others).map(H.fold), stay: away || !at && !word, act: () => { if (at || word) d.go(x) } }
    }
    function rows(l) { return (Array.isArray(l) ? l : []).slice(0, 500).map(row).filter(Boolean) }

    // ---- names. Ours are there before the clerk is, and get from it what they say
    readonly property var own: [{ key: "mail", name: "Mail", note: "Opens", at: "mail:", others: ["email", "e-mail", "my letters", "inbox"] }, { key: "files", name: "Files", note: "Opens", at: home, others: ["folders", "home folder", "file manager"] }, { key: "notes", name: "Notes", note: "Opens", at: "notes:", others: ["write", "text editor"] }]
    property var heard: []; property var said: []      // the names, and the words of the sheet in front, as the clerk gave them
    readonly property var all: { const l = rows(own); for (const h of rows(heard)) { const i = l.findIndex(x => x.key === h.key); if (i < 0) l.push(h); else l[i] = Object.assign({}, h, { note: h.note || l[i].note, others: l[i].others.concat(h.others) }) } return l }
    // Without those that stand there as a window, a project as a Flare: the folder with its name is something else
    readonly property var names: all.filter(h => !h.at.startsWith("tab:") && !(h.at.endsWith("#") ? Niri.workspaces.some(w => H.fold(H.flat(w.name)) === h.names[0]) : Niri.windows.some(w => w.app_id === "astrid-sheet" && H.flat(w.title) === h.name)))
    function also(name) { return all.find(h => h.name === name)?.others ?? [] }      // and those are found by the same words
    readonly property var tabs: all.filter(h => h.at.startsWith("tab:") && !Niri.windows.some(w => /firefox/i.test(w.app_id) && Niri.titleOf(w) === Niri.titleOf({ app_id: w.app_id, title: h.name.slice(9) })))
    readonly property var front: Niri.windows.find(w => w.id === Niri.last && (Niri.at?.middle.includes(w.id) ?? true)) ?? null
    readonly property bool browser: /firefox/i.test(front?.app_id ?? "")
    readonly property var words: rows(said).filter(h => h.word || h.at).map(h => Object.assign(h, { stay: asks(h) }))
    property bool fresh: false      // last of all that is new with each opening: the Line's own rows are made after it, once and not once for each
    onOpenChanged: {
        if (!open) return fresh = false
        said = []; going = ""
        since = Date.now(); Keeper.sheet({ do: "names" }, r => { if (Array.isArray(r.rows)) d.heard = r.rows })
        if (front?.app_id === "astrid-sheet") Keeper.sheet({ do: "words" }, r => { if (d.open) d.said = r.rows ?? [] })
        fresh = true
    }
    // Some words want more than Enter: "New branch …" is refused without a name. Then it stands in the Line to be typed on, and the row says all of it
    function asks(h) { return !!h.word && h.name.endsWith("…") }
    function ends(t) { for (const h of words.filter(asks)) { const n = h.name.slice(0, -1).trim() + " "; if (H.fold(t).startsWith(H.fold(n)) && t.length > n.length) { const text = t.slice(n.length).trim(); return Object.assign({}, h, { key: h.key + " …", stay: false, name: n + '"' + text + '"', act: () => d.go(h, text) }) } } return null }

    // ---- finds: 250 ms after the last key and for two seconds, on a connection of their own. Closing it ends the search
    readonly property string typed: open ? text.trim() : ""
    readonly property bool lead: /^((install|remove|uninstall) +\S|(updates?|upgrade)( +(everything|all|programs|(the )?system))?$|get +[\w.-]+\/[\w.-]+$)/i.test(typed)      // nothing else can be meant, so what is found comes first and the Line waits for it
    property var came: []; property string of: ""; property string missed: ""; property bool over: true; property var search: null
    onTypedChanged: {
        search?.destroy(); search = null; wait.stop(); missed = ""; going = ""
        const none = typed.length < 3 || /^(note|write down|music|play)[,:]? /i.test(typed) || H.sum(typed) !== null
        if (none || lead || !of || !typed.startsWith(of) && !of.startsWith(typed)) { came = []; of = "" }      // what stands there goes on standing there until something new comes, or the Line would jump with each key
        over = none; if (!none) wait.restart()
    }
    Timer { id: wait; interval: 250; onTriggered: d.look() }
    function look() { if (over || search) return; wait.stop(); search = one.createObject(d); search.connected = true }      // also at once, when Enter waits for it
    function got(l) { if (of !== typed) came = []; of = typed; const have = came.map(h => h.key); came = came.concat(l.filter(h => !have.includes(h.key))) }
    function done(words) { if (of !== typed) came = []; over = true; missed = typeof words === "string" ? H.flat(words) : ""; search?.destroy(); search = null }
    Component {
        id: one
        Socket {
            id: s
            path: Keeper.sheets
            parser: SplitParser { onRead: line => { if (s !== d.search) return; const m = Keeper.parsed(line); if (Array.isArray(m.rows) && m.rows.length) d.got(m.rows.filter(h => h)); if (m.done || m.error) d.done(m.left) } }
            onConnectedChanged: if (connected) { write(JSON.stringify({ do: "rows", words: d.typed.slice(0, 300), front: Core.place }) + "\n"); flush() } else if (s === d.search) d.done()
            onError: if (s === d.search) d.done()
            property Timer limit: Timer { running: true; interval: 2500; onTriggered: if (s === d.search) d.done("Not everything was looked at") }
        }
    }
    readonly property var finds: rows(came).filter(h => !lead || /^(none|at:(arch|flathub|remove|update)):/.test(h.key) || /^(remove|get)$/.test(h.word))
    // Your devices, and where they are. As text in between: whatever else is found, the Line's own rows are not made anew for it
    readonly property string near: JSON.stringify(came.filter(x => /^world:(show\/|devices$)/.test(x?.at)))
    readonly property var things: rows(JSON.parse(near))
    function shop(h) { return /^(arch|flathub):/.test(h.at ?? "") }
    // Where they stand among what the Line found by itself, whose last row asks Astrid. kept: what the person has chosen, which stays
    function join(l, most, kept, lead) {
        const ask = l[l.length - 1], mine = l.slice(0, -1)
        if (lead) return [...finds.length ? finds.slice(0, most - 1) : [{ key: "none:wait", name: over ? "Nothing answers right now" : "Looking", note: over ? "Try again in a moment" : "", stay: true, act: () => {} }], Object.assign({}, ask, { first: false })]
        // A program to install is worth a row only for a name that nothing here has
        const have = [...mine, ...finds].some(h => !shop(h) && H.score(H.fold(typed), h.names ?? [H.fold(h.name)], h.others) > 60)
        // What a device may do has four answers, and none of them goes for a file
        const some = finds.filter(h => !mine.some(x => x.key === h.key) && !(have && shop(h))), top = mine.slice(0, Math.max(mine.findIndex(h => h.key === kept) + 1, most - 1 - Math.min(/^(door|leave):/.test(mine[0]?.key) ? 2 : 3, some.length))), room = Math.min(3, most - 1 - top.length)
        const every = some.find(h => h.at.startsWith("find:")), rest = some.filter(h => h !== every), out = every || rest.length > room ? rest.slice(0, room - 1).concat(every ?? rows([{ key: "find", name: "Show all with '" + of + "'", at: "find:" + of }])) : rest
        const mark = some.find(h => h.key === kept); if (mark && !out.includes(mark)) out[Math.max(0, out.length - 1)] = mark
        return [...top, ...out.slice(0, room), ask]
    }

    // ---- what came just now
    readonly property var news: News.list.filter(x => !x.until || x.until > since).map(x => ({ key: x.key, of: row(x.hit)?.key, name: x.name, note: x.note, names: [H.fold(x.name)], others: [], toss: x.hit.no ? () => d.go(x.hit.no) : null, act: () => { if (x.until !== Infinity) News.list = News.list.filter(y => y !== x); d.go(x.hit) } }))

    // ---- what plays, whoever plays it: the one that began last, or that was paused in the last ten minutes
    Variants { id: players; model: Mpris.players.values; Scope { required property var modelData; readonly property bool on: modelData?.isPlaying ?? false; property real at: 0; onOnChanged: at = Date.now(); Component.onCompleted: if (on) at = Date.now() } }
    readonly property var plays: {
        const l = players.instances.filter(p => p.on || p.at > since - 600000).sort((a, b) => b.on - a.on || b.at - a.at), p = l[0]?.modelData; if (!p) return []
        const title = H.flat(p.trackTitle).slice(0, 120), who = H.flat(p.trackArtist).slice(0, 80), name = [title, who].filter(Boolean).join(", ") || H.flat(p.identity) || "Music"
        return [{ key: "plays", name, note: (p.isPlaying ? "Plays. Enter pauses" : "Paused. Enter goes on") + (p.canGoNext ? ", Right next" : ""), names: [title, who, name].map(H.fold), others: ["music", "song", "video", "pause", "play", "next"], act: () => p.togglePlaying(), right: p.canGoNext ? () => p.next() : null }]
    }

    // ---- a program that closed its window and still runs. Its own menu has the word that ends it
    function entry(i) { return DesktopEntries.heuristicLookup(i.id) ?? DesktopEntries.applications.values.find(e => H.fold(e.name) === H.fold(i.id)) }
    readonly property var tray: SystemTray.items.values.map(i => ({ i, name: (H.flat(entry(i)?.name) || H.flat(i.title) || H.flat(i.id) || "A program").slice(0, 40) }))
        .filter(({ i, name }) => !Niri.windows.some(w => H.fold(Niri.nameOf(w)) === H.fold(name) || H.fold(w.app_id) === H.fold(i.id)))
        .map(({ i, name }) => ({ key: "tray:" + i.id, name: name + ", still running", note: "Shows it, Ctrl+W ends it", names: [H.fold(name)], others: ["still running"], act: () => { d.opens(name); const e = i.onlyMenu && entry(i); if (e) Niri.spawn([...e.command]); else i.activate() }, shut: () => { d.ending = { i, name }; limit.restart(); d.end() } }))
    property var ending: null
    QsMenuOpener { id: menu; menu: d.ending?.i.menu ?? null; onChildrenChanged: d.end() }
    Connections { target: menu.children; function onValuesChanged() { d.end() } }
    Timer { id: limit; interval: 2000; onTriggered: if (d.ending) { Keeper.said(d.ending.name + " has no word that ends it. Enter shows it", false); d.ending = null } }
    function end() { const e = ending && menu.children?.values.find(x => /^(quit|exit|close|beenden|quitter|salir)\b/i.test(H.flat(x.text).replace(/[_&]/g, ""))); if (e) { ending = null; e.triggered() } }
}
