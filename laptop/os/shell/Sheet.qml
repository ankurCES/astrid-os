import QtQuick
import Quickshell
import "hits.js" as H

// One sheet: a road, a sentence, and below them rows, a text or something to look at. sheets.qml speaks with the clerk, who says what stands here
FloatingWindow {
    id: w
    property var view; property int number; property string at; property bool called: false; property bool back: false        // called: somebody opened it and wants it in the middle; back: it was open when somebody signed out
    property var s: ({ road: [], fact: "", says: "", rows: [], fields: [], foot: [], yes: "" }); property bool has: false
    // The engine knows a window by its title alone, and two sheets may have the same one. So each is first called by its number
    readonly property string named: /^world:/.test(at) ? H.flat(s.title || "World") : /^(mail|mailto):/.test(at) ? "Mail" + s.road.slice(1).map(r => ", " + H.flat(r[0])).join("") : /^find:/.test(at) ? "Everything" : s.road.length > 1 ? s.road.slice(1).map(r => H.flat(r[0])).reverse().join(", ") : H.flat(s.road[0]?.[0])
    title: id < 0 && !sure ? "Sheet " + number : named; color: Tokens.glass ? "transparent" : Tokens.sheet; surfaceFormat.opaque: false; visible: has; implicitWidth: called ? 896 : 500; implicitHeight: called ? 720 : 370

    // ---- where it stands, as in Piece.qml
    property int id: -1; property bool sure: false; Timer { running: w.visible && w.id < 0; interval: 1000; onTriggered: w.sure = true }
    readonly property var seen: Niri.windows; onSeenChanged: if (id < 0 && has) { const x = seen.find(x => x.app_id === "astrid-sheet" && x.pid === Quickshell.processId && x.title === "Sheet " + number); if (x) { id = x.id; if (called) come() } }
    readonly property var flare: Niri.field?.flares.find(x => x.things.some(t => t.id === id)) ?? null; readonly property var thing: flare?.things.find(t => t.id === id) ?? null
    readonly property bool middle: !flare || flare.middle.includes(id); readonly property bool near: (Niri.field?.distance ?? 0) === 0
    readonly property bool covered: !middle && near && (flare.wide || flare.things.some(t => flare.middle.includes(t.id) && t.rect.width >= flare.rect.width - 1 && t.rect.height >= flare.rect.height - 1))
    readonly property string how: view.locked || !visible || covered || flare && near && !Niri.workspaces.find(x => x.id === flare.workspace)?.is_active ? "away" : middle && near && placed ? "middle" : "rest"
    readonly property bool placed: !!flare || called || sure || id >= 0 && !early        // what Astrid opens is in the middle only when the engine says so: until then nobody has seen it
    onHowChanged: tell(); onVisibleChanged: tell()
    // Whether the person has looked at it, which is more than that it stands in the middle: what Astrid opens where nothing was comes there by itself. They called it, brought it there, or used a key or the pointer on it. When what stood there is gone, it moved up by itself
    property bool own: false; function mine() { if (own || Niri.field?.held === id) return; own = true; tell() }
    property bool brought: false; property var stood: []; onFlareChanged: if (flare?.middle.length && !flare.middle.includes(id)) stood = flare.middle
    onMiddleChanged: brought = middle && !!flare && Niri.field?.held !== id
    Timer { running: !w.own && w.how === "middle" && !Niri.field?.moving; interval: 600; onTriggered: { hover.on = true; if (w.brought && Niri.windows.some(x => w.stood.includes(x.id))) w.mine() } }        // while it moves the pointer only seems to
    function come() { own = true; if (id >= 0) Niri.go(id); else called = true }
    // Right after signing in the Flares put back what was open, and can take a new sheet for one of those: it stands at the side, and in the middle a frame or a sheet of last time. Whoever calls it once more wants it
    Timer { id: young; interval: w.back ? 20000 : 3000; running: w.id >= 0 }
    readonly property bool early: young.running; readonly property bool pushed: called && early && !middle && near && flare.middle.some(i => Niri.windows.find(x => x.id === i)?.app_id === "astrid-home" || Object.values(view.sheets).some(x => x.id === i && x.back && x.early)); onPushedChanged: if (pushed) come()
    function tell() { if (visible) view.send({ do: "seen", at, how, ids: chosen().ids.slice(0, 50), line: place === "text" ? text.item?.line ?? 0 : 0, keys: view.hand === number, own }) }
    // The engine asks for the small size at rest. In the middle it is small only until the large one comes. One of a pair is narrow, but never low
    readonly property bool low: width < 560 && height < width; readonly property bool rest: low && !(middle && slow.gone); Timer { id: slow; property bool gone: false; running: w.middle && w.low; interval: 600; onTriggered: gone = true; onRunningChanged: if (running) gone = false }
    readonly property bool far: rest || !!flare && (!middle || !near)
    readonly property bool keyboard: box.Window.active; onKeyboardChanged: { if (keyboard) { view.hand = number; take() } else commit(true); tell() }

    // ---- what the clerk says
    property string going; property string said; property string enter; property bool unsaved: false; property real drawn: 0; property real lastKey: 0; property real lastWord: 0; property real lastLetter: 0; property real lastStep: 0; onEnterChanged: if (!enter) said = ""        // going: another address is on its way; enter: what Enter does while the bottom line says it; drawn: when the rows last changed; lastKey: when one was last pressed in this sheet; lastWord, lastStep: when somebody last typed to narrow, and last went to another row
    property bool coming: false; property var ahead: []; property bool enters: false        // keys that came before the next sheet did are for that one; an Enter that came before its row waits for it
    function forget() { coming = enters = false; going = ""; late.stop(); ahead = []; went = [] }
    // Rows that are being deleted are gone here at once, so the next Delete means the next row. They stand there again if it did not work
    property var went: []; property int done: 0
    property var held: null        // came while a name was being typed into a row: that row must not go away under the hands
    function show(d) {
        if (naming && d.at === shows) return held = d
        if (has && d.at === shows && s.body && d.body?.id !== s.body.id) commit(true)        // the text goes away under the hands: what was typed last is kept first
        if (has && d.at === shows && s.body && !d.body && text.item?.has && (fresh() || view.busy(at, s.body.id) || keyboard && Date.now() - lastLetter < 2000)) { maybe = true; sent = "\0"; return commit(false) }        // somebody took the file away in the middle of a sentence: it stays under the hands, and the clerk writes it anew
        const same = has && d.at === shows, before = same && !typed && (page.contentY > 0 || place === "text" && !s.body?.fixed === !d.body?.fixed || Date.now() - lastKey < 3000) ? spot() : null, body = d.body, was = s, anew = !same || !(s.rows.length || s.body || s.fields.length || s.look); shows = d.at;        // anew: nothing stood here so far but "Looking"
        view.heard(); if (!same) { coming = false; going = ""; late.stop(); went = []; done = 0; lastKey = 0 }
        const back = done && done === went.length ? [].concat(...went).filter(id => d.rows.some(r => r.id === id)) : []        // it was not done, or it is asked first
        went = went.slice(done); done = 0; s = d; opened = same ? opened : ({}); if (!same) { typed = asks = naming = cur = ""; list = []; look = all = false; marked = []; lead = 0; maybe = false; dirty = {}; values = {}; enters = false }
        if (JSON.stringify(was.fields.map(f => f.id)) !== JSON.stringify(d.fields.map(f => f.id))) { fields = d.fields.map(f => f.id); all = false; marked = [] }        // what was chosen in a form is not chosen in what comes after it
        for (const f of d.fields) if (!same || !dirty[f.id] && !view.busy(at, f.id)) values[f.id] = f.value
        valued()
        text.turn(body ? d.at + "\n" + body.id : "")
        if (body) {
            const t = text.item, mine = same && t.has && (fresh() || view.busy(at, body.id)); if (!same) unsaved = false
            t.body = Object.assign({}, body, { text: undefined }); const brings = body.text !== undefined && !mine; if (brings) { const p = same ? null : view.pens[at + "\n" + body.id]; t.set(p ? p.next : body.text, !t.has); t.has = true; if (body.end && !t.input.activeFocus) { t.input.cursorPosition = t.input.length; Qt.callLater(t.moved) } known = p ? p.known : body.hash; base = p ? p.base : body.text; sent = p ? p.next : body.text }        // p: it was closed before all of it was kept. end: who comes back to it goes on where it ends
            if (!mine) { if (brings || JSON.stringify(t.gold) !== JSON.stringify(body.gold)) t.came(body.gold); t.marks = body.marks; unsaved = body.unsaved ?? false }
            const line = same || t.input.cursorPosition > 1 ? 0 : spots[d.at]?.line; if (body.line) Qt.callLater(() => { enterText(); jump(body.line) }); else if (line > 1) Qt.callLater(() => jump(line))
        }
        if (d.face === "look") look = true; else if (looks) look = false
        looks = d.face === "look"; if (!looks) { if (same && !lastKey && place === "rows") cur = ""; const first = same && typed && place === "rows" && lastWord > lastStep; narrow(!first && (anew || !lastKey) ? from(d) : ""); if (first) { cur = list.find(can)?.id ?? ""; keep() } }        // at the top of a list that nobody has in hand, what comes new is seen, and nobody has chosen yet
        if (d.on && d.rows.some(r => r.id === d.on)) { cur = d.on; keep() } else if (back.length) { cur = back[0]; marked = back.length > 1 ? back : []; keep() } else if (before) { stay(before); if (place === "text" && !text.item?.input.text) lead = 0 }        // the letter went out: nothing is written that would jump
        if (was.rows.length !== d.rows.length || was.rows.some((r, i) => r.id !== d.rows[i].id)) drawn = Date.now()
        has = true; if (anew) { begin(); if (spots[at]) page.contentY = clamp(spots[at].y); if (place === "rows") keep() }
        if (body && (!same || was.body?.kind !== body.kind)) paints.start()        // the letters first, then their colors
        if (place === "text" ? !body : place >= d.fields.length) place = "rows"        // the place with the keyboard is not there any more
        if (waits && !s.part) ask.restart()
        if (enters && (row() || !waits)) { enters = false; if (row()) deeper(false) }
        while (ahead.length && !coming) again(ahead.shift())
    }
    Timer { id: paints; interval: 1; onTriggered: text.item?.color() }
    property string shows; property bool looks: false
    function hear(d) { if (d.over) forget(); if (/^(delete|bin)$/.test(d.word)) done++; enter = d.enter ?? ""; said = H.flat(d.words); hush.restart(); if (/^Opening /.test(said)) opens.restart() }
    // What Enter opened from here comes into the middle, as from the Line. Not when somebody pressed another key since: then it rests at its home
    Timer { id: opens; interval: 8000 } Timer { id: fetch; property int of; interval: 450; onTriggered: if (w.keyboard) Niri.go(of) }
    Connections { target: Niri; function onOpened(id) { if (opens.running && !Niri.awaited(id)) { opens.stop(); fetch.of = id; fetch.restart() } } }
    Timer { id: hush; interval: 6000; onTriggered: { w.said = ""; w.enter = "" } }
    Timer { id: late; interval: 300; onTriggered: w.going = "Looking" }
    readonly property string says: view.lost || going || (typed && !list.length && (s.rows.length || s.for) && !waits ? "Nothing here is called '" + typed.trim() + "'. Escape shows all again" : look && row()?.text || (s.yes === "commit" && marked.length ? "Commits the " + (marked.length > 1 ? marked.length + " chosen parts" : "chosen part") + ", the rest stays as it is" : s.says))

    // ---- the ways from sheet to sheet. Who comes back stands where he left
    property var trail: []; property var spots: ({})
    function go(to) { commit(true); spots[at] = { cur, y: page.contentY, line: text.item?.line }; if (!backs) trail = trail.concat({ at, line: place === "text" ? text.item?.line ?? 0 : 0 }).slice(-50); backs = false; came = at; at = to; tell() }
    // The same thing under another name: the text, its cursor and the way back in it stay as they are
    function renamed(to) {
        const other = a => a === at ? to : a; for (const k of text.kept) if (k.key.startsWith(at + "\n")) { if (text.now === k.key) text.now = to + k.key.slice(at.length); k.key = to + k.key.slice(at.length) }
        trail = trail.map(p => ({ at: other(p.at), line: p.line })); spots[to] = spots[at]; shows = other(shows); forget(); at = to; tell()
    }
    property bool backs: false; property string came
    function from(d) { if (backs || !d.first || spots[d.at]) return arrives(d); return d.first }
    function arrives(d) { const p = spots[d.at]; return p && d.rows.some(r => r.id === p.cur) ? p.cur : d.rows.find(r => r.to && r.to === came)?.id ?? "" }
    function walk(to, beside) { if (!to) return; commit(true); enter = said = ""; if (!beside) { coming = true; late.restart() } view.send(beside ? { do: "go", at, to, beside: true } : { do: "go", at, to }) }
    function further() { if (coming) { forget(); return view.send({ do: "go", at, to: at }) } if (s.road.length > 1) walk(s.road[s.road.length - 2][1]) }
    function before() {
        const p = trail.pop(); if (!p) return
        if (p.at === at) { if (p.line && text.item) jump(p.line) } else { backs = true; walk(p.at.startsWith("/") && p.line > 1 ? p.at + ":" + p.line : p.at) }
    }
    function jump(line) { const t = text.item; t.show(t.startOf(line), 0); page.contentY = clamp(t.y + t.yOf(line) - page.height / 3) }

    // ---- rows: which ones are there, and which one is meant
    property string typed; property var list: []; property string cur; property var marked: []; property bool all: false; property string edge; property var opened: ({}); property bool look: false; property string naming
    property var folded: null        // the rows as they are searched, made with the first letter
    readonly property bool waits: typed.trim() !== "" && (!!s.part || !!s.more && !!s.narrows && s.for !== typed.trim())        // whether rows for these letters are still on their way
    function can(r) { return r && r.kind !== "head" && r.kind !== "diff" }
    function narrow(want) {
        const q = H.fold(typed.trim()); let l = s.rows
        if (q && s.for !== typed.trim()) { if (folded?.of !== s.rows) folded = Object.assign(s.rows.map(r => ({ r, names: [H.fold(r.text)], others: [H.fold((r.note ?? "").slice(0, 400))] })), { of: s.rows }); const all = folded.filter(f => can(f.r)).map(f => [H.score(q, f.names, f.others), f.r]).filter(f => f[0] > 0), good = all.filter(f => f[0] >= 50); l = (good.length ? good : all).sort((a, b) => b[0] - a[0]).map(f => f[1]) }
        if (went.length) { const gone = [].concat(...went); l = l.filter(r => !gone.includes(r.id)) }
        let ids; const has = id => l.some(r => r.id === id && can(r)), was = list, old = Math.max(0, was.findIndex(r => r.id === cur)), stays = r => (ids = ids ?? new Set(l.filter(can).map(r => r.id))).has(r.id); list = l; if (marked.length) marked = marked.filter(id => stays({ id }))
        if (want && has(want)) cur = want
        else if (!cur || !has(cur)) cur = (was.slice(old).find(stays) ?? was.slice(0, old).reverse().find(stays) ?? l.find(can))?.id ?? ""        // what stood under the cursor went away: the next one, or else the one before
        chose.restart()
    }
    onCurChanged: { if (!chose.running) tell(); chose.restart() } Timer { id: chose; interval: 150; onTriggered: w.tell() }
    // Where the chosen row stands on the screen, and it stands there again when others came or went above it
    function spot() { const p = rows.place(cur); if (place === "text" && text.item) return { text: true, y: text.y - page.contentY }; return p && p.y + p.h > page.contentY && p.y < page.contentY + page.height ? { id: cur, y: page.y + rows.y + p.y - page.contentY } : { y: page.contentY } }
    property real lead: 0
    function stay(b) {
        if (!b.id && !b.text) return page.contentY = clamp(b.y)
        const p = b.text ? { y: text.y - rows.y } : rows.place(cur); if (!p) return
        const want = b.text ? text.y - b.y : page.y + rows.y + p.y - b.y; const n = Math.min(lead, want); lead -= n; page.contentY = want - n        // above the first row there can be too little to stand on: then an empty strip, until the next key
    }
    function clamp(y) { return Math.max(0, Math.min(y, page.contentHeight - page.height)) }
    function sight(y, h) { if (y < page.contentY) page.contentY = Math.max(0, y); else if (y + h > page.contentY + page.height) page.contentY = y + h - page.height }
    function keep() { if (lead) { page.contentY = Math.max(0, page.contentY - lead); lead = 0 } const p = rows.place(cur), i = list.findIndex(r => r.id === cur); if (p) i >= 0 && !list.slice(0, i).some(can) ? page.contentY = 0 : sight(rows.y + p.y, Math.min(page.height, p.h)) }
    // A row higher than the page is read before the next one is chosen
    function within(d) { const p = rows.place(cur); if (!p || p.h <= page.height) return false; const y = rows.y + p.y, to = Math.max(y, Math.min(page.contentY + d, y + p.h - page.height)); if (to === page.contentY) return false; page.contentY = to; return true }
    function chosen() { return all && s.more ? { ids: [], all: true, words: typed.trim() } : { ids: all ? list.filter(can).map(r => r.id) : marked.length ? marked : cur ? [cur] : [] } }
    function step(d, shift) {
        lastStep = Date.now()
        const l = list.filter(can), i = l.findIndex(r => r.id === cur), n = Math.max(0, Math.min(l.length - 1, i + d)); if (!l.length) return false; if (n === i) return false
        if (shift) { if (!marked.length) edge = cur; const a = Math.min(n, l.findIndex(r => r.id === edge)), b = Math.max(n, l.findIndex(r => r.id === edge)); marked = l.slice(a, b + 1).map(r => r.id) } else marked = []
        all = false; cur = l[n].id; enter = ""; keep(); if (look) peek(); return true
    }
    function row() { return list.find(r => r.id === cur) ?? null }
    function deeper(beside) {
        if (enter) { const to = enter; enter = ""; return walk(to, beside) }
        const r = row(); if (!r) return
        if (r.kind === "text" && !beside) { const b = spot(); opened = Object.assign({}, opened, { [r.id]: !rows.unfolded(r) }); stay(b); sight(rows.y + rows.place(r.id).y, Math.min(page.height, rows.place(r.id).h)) }
        else if (r.to) walk(r.to, beside); else { word("open"); if (typed) type("") }
    }
    function peek() { view.send({ do: "look", at, id: cur }) }
    function shut() { if (!look || !list.some(can)) return false; look = false; view.send({ do: "look", at, id: "" }); return true }        // where nothing but a picture is, there is nothing to go back to in here
    function type(t) { typed = t; lastWord = Date.now(); enters = false; enter = ""; if (t && !s.rows.length && !s.part && !s.for) typed = ""; narrow(""); if (typed) cur = list.find(can)?.id ?? ""; marked = []; all = false; keep(); if (s.more || s.for) ask.restart() }
    Timer { id: ask; interval: 120; onTriggered: w.view.send({ do: "narrow", at: w.at, words: w.typed.trim() }) }

    // ---- words, and what was typed goes before them
    property var dirty: ({}); property var values: ({}); property string known; property string base; property var fields: []; signal valued()
    // A second after the first letter that is not kept, not after the last: who types on and on would have nothing on the disk
    function soon() { if (!pause.running) pause.start() }        // ponytail: the whole text each time, 9 ms for half a megabyte. If that is ever felt: send only what changed
    function touched(id) { dirty[id] = true; soon() }
    // Whether the text is another one than the clerk has. Asked only when something may have changed, as a long text is slow to compare
    property bool maybe: false; property string sent
    function fresh() { return maybe && (maybe = text.item.words() !== sent) }
    Timer { id: pause; interval: 1000; onTriggered: { w.commit(false); w.tell() } }
    function commit(save) {
        pause.stop(); const b = s.body
        for (const f of s.fields) if (dirty[f.id] && f.kind !== "secret") { delete dirty[f.id]; view.write(at, f.id, values[f.id], false, Qt.md5(f.value), f.value) }
        if (b && text.item?.has && (fresh() || save && b.asked && unsaved)) {
            const now = text.item.words(); if (now.length > 5e6) return hear({ words: "This text is too long to be kept. Cut some of it out" })
            maybe = false; sent = now; if (b.asked) unsaved = !save; view.write(at, b.id, sent, save && !!b.asked, known, base)
        }
    }
    function wrote(field, hash, text) { if (field === s.body?.id) { known = hash; base = text } }
    function word(name, more) { commit(name !== "take"); const c = place === "rows" ? chosen() : { ids: [] }; view.send(Object.assign({ do: "word", at, word: name }, c, more)); if (/^(delete|bin)$/.test(name) && !more) { went = went.concat([c.ids.filter(id => list.find(r => r.id === id)?.kind === "row")]); narrow(""); keep(); if (look && cur) peek() } }
    function yes() {
        if (asks && text.item?.exact) { const n = text.item.become(sought); ends(); return hear({ words: n ? n.toLocaleString(Qt.locale("en_US"), "f", 0) + (n > 1 ? " places" : " place") + " changed. Ctrl+Z takes it back" : "That does not stand here any more" }) }
        if (s.yes === "commit" && marked.length) return word("only", { ids: marked })        // the cursor may stand in the sentence by now
        const secret = s.fields.find(f => f.kind === "secret"); if (!s.yes) return; word(s.yes, secret ? { text: values[secret.id] ?? "" } : s.yes === "tick" && text.item ? { ids: [String(text.item.line)] } : {}); if (secret) { values[secret.id] = ""; valued(); lastKey = 0 }        // what comes after a sign-in is another page, and nobody has that in hand yet
    }
    function astrid() { commit(false); view.send({ do: "ask", at, ids: place === "rows" ? chosen().ids : [] }) }

    // ---- who has the keyboard: the rows, the text, or a field by its number
    property var place: "rows"; property string asks; property string sought      // asks: "Find" or "Line", while its words are typed
    function begin() { const f = s.fields.findIndex(f => !f.value); place = s.face === "text" || !list.some(can) ? s.fields.length && (!s.body || f === 0) ? Math.max(0, f) : s.body ? "text" : "rows" : "rows"; page.contentX = 0; if (place !== "rows" || !cur) page.contentY = 0; take() }
    function take() { if (rest) return keys.forceActiveFocus(); if (place === "text" && !asks && text.item) text.item.input.forceActiveFocus(); else if (typeof place === "number" && fieldsAt.itemAt(place)) fieldsAt.itemAt(place).take(); else keys.forceActiveFocus() }
    onPlaceChanged: take(); onRestChanged: take(); onAsksChanged: take(); onNamingChanged: if (!naming) { take(); if (held) { const d = held; held = null; show(d) } }
    function enterText() { if (!s.body) return false; place = "text"; take(); return true }
    function leave() { if (list.some(can)) { place = "rows"; keep() } else further() }
    function turn(back) {        // Tab: rows, text, then the fields
        const its = [list.some(can) ? ["rows"] : [], s.body ? ["text"] : [], s.fields.map((_, i) => i)], order = [].concat(...(s.face === "text" ? its.reverse() : its)), i = order.indexOf(place); if (order.length) place = order[(i + (back ? order.length - 1 : 1)) % order.length]
    }
    // Enter: the next field, past empty ones for more people and past a subject that stands there, then the text
    function next(i) { do i++; while (i < s.fields.length && s.body && (s.fields[i].kind === "people") === !values[s.fields[i].id]); place = i < s.fields.length ? i : "text" }

    // Keys that mean the same everywhere. True: it was one of them
    function common(e) {
        const ctrl = e.modifiers & Qt.ControlModifier, shift = e.modifiers & Qt.ShiftModifier, k = e.key; e.accepted = true; mine()
        if (e.modifiers & Qt.MetaModifier || e.modifiers & Qt.AltModifier && !ctrl && e.text >= " ") { e.accepted = e.text >= " "; return true }        // Super+C is no letter, and would stand there instead of what is chosen
        if (coming && (walks.includes(k) || !ctrl && !(e.modifiers & Qt.AltModifier) && !/^\u007f?$/.test(e.text))) { if (k === Qt.Key_Escape) further(); else if (!going || ahead.length || !/[\r\n]/.test(e.text)) ahead.push({ key: k, text: e.text, modifiers: e.modifiers }); return true }        // who sees "Looking" and presses Enter once more does not mean what comes
        if (ctrl && (k === Qt.Key_Return || k === Qt.Key_Enter)) yes(); else if (ctrl && k === Qt.Key_Space) astrid(); else if (ctrl && k === Qt.Key_N) word("new"); else if (e.modifiers & Qt.AltModifier && k === Qt.Key_Left) before()
        else return e.accepted = false
        return true
    }
    readonly property var walks: [Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End]
    function again(e) {        // a key that waited for this sheet
        const t = e.text.replace("\r", "\n"), i = place === "text" ? text.item.input : fieldsAt.itemAt(place)?.input; if (place === "rows") return press(e)
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) turn(e.key === Qt.Key_Backtab); else if (i && !i.readOnly && (t >= " " || t === "\n" && place === "text")) { if (place === "text") text.item.put(i.cursorPosition, i.cursorPosition, t); else i.insert(i.cursorPosition, t) }
    }
    function press(e) {
        lastKey = Date.now(); opens.stop(); fetch.stop(); if (common(e)) return
        const ctrl = e.modifiers & Qt.ControlModifier, shift = e.modifiers & Qt.ShiftModifier, k = e.key; e.accepted = true
        if (asks) return inquire(e, k, shift)
        if (!shift && !look && (k === Qt.Key_Up && within(-96) || k === Qt.Key_Down && within(96) || k === Qt.Key_PageUp && within(48 - page.height) || k === Qt.Key_PageDown && within(page.height - 48))) return
        if (k === Qt.Key_Up || k === Qt.Key_Down) { if (!step(k === Qt.Key_Up ? -1 : 1, shift) && k === Qt.Key_Down && !shift && !look) enterText() }
        else if (k === Qt.Key_PageUp || k === Qt.Key_PageDown) step((k === Qt.Key_PageUp ? -1 : 1) * Math.max(1, Math.floor(page.height / 38.5) - 1), shift)
        else if (k === Qt.Key_Home || k === Qt.Key_End) step(k === Qt.Key_Home ? -1e6 : 1e6, shift)
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) turn(k === Qt.Key_Backtab)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right) { if (waits && !row()) enters = true; else deeper(!!shift) }
        else if (k === Qt.Key_Escape || k === Qt.Key_Left) { if (typed) type(""); else if (shut()); else if (marked.length || all) { marked = []; all = false } else further() }
        else if (k === Qt.Key_Backspace) type(typed.slice(0, -1))
        else if (k === Qt.Key_Delete) word(shift ? "bin" : "delete")
        else if (k === Qt.Key_F2 && !look) naming = cur
        else if (k === Qt.Key_F8 && at.includes("#")) word("next", { ids: [], text: shift ? "back" : "" })
        else if (ctrl && k === Qt.Key_A) { all = true; chose.restart() }
        else if (ctrl && k === Qt.Key_Z) { if (!shift && !row()?.gold && s.body?.gold?.length) word("put-back", { ids: [String(s.body.gold[0][0])] }); else word(shift ? "again" : row()?.gold ? "put-back" : "back") }
        else if (!s.body && s.fields.length && s.face === "text" && (ctrl ? k === Qt.Key_V : e.text > " " && e.text !== "\u007f")) { const n = s.fields.findIndex(f => !w.values[f.id]); place = n < 0 ? s.fields.length - 1 : n; const i = fieldsAt.itemAt(place).input; ctrl ? i.paste() : i.insert(i.length, e.text) }
        else if (ctrl) { const what = ({ [Qt.Key_C]: "copy", [Qt.Key_X]: "cut", [Qt.Key_V]: "paste", [Qt.Key_S]: "save", [Qt.Key_U]: "unread" })[k]; if (what) word(what); else e.accepted = false }
        else if (k === Qt.Key_Space && !typed) { if (!shut() && cur) peek() }
        else if (e.text && e.text >= " " && e.text !== "\u007f" && !look) type(typed + e.text)
        else e.accepted = false
    }
    function inquire(e, k, shift) {
        const t = text.item
        if (k === Qt.Key_Escape) ends()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (asks === "Line") { const n = parseInt(sought); asks = ""; if (n) { mark(); jump(Math.min(n, t.lines)) } } else if (t.exact && !shift) t.becomes(sought); else t.next(!!shift) }
        else if (k === Qt.Key_F8) t.next(!!shift)
        else if (e.modifiers & Qt.ControlModifier && k === Qt.Key_H) seeks(true)
        else if (k === Qt.Key_Backspace || e.text && e.text >= " " && e.text !== "\u007f" || e.modifiers & Qt.ControlModifier && k === Qt.Key_V) {
            sought = k === Qt.Key_Backspace ? sought.slice(0, -1) : sought + (e.modifiers & Qt.ControlModifier ? Quickshell.clipboardText.split("\n")[0] : e.text); if (asks !== "Find") return
            t.input.deselect(); t.seek = sought; const to = t.finds.find(p => p >= started) ?? t.finds[0]; said = ""; if (to !== undefined) t.show(to, sought.length); else if (sought) hear({ words: "'" + sought + "' does not stand here" })
        }
        else e.accepted = false
    }
    property int started: 0
    function ends() { const t = text.item; t.seek = ""; t.exact = false; asks = "" }
    // Ctrl+H is for the word that is chosen, or that was just found
    function seeks(other) { const t = text.item, i = t.input, s = i.selectedText; if (other && i.readOnly) return; if (other && s && !/[\n\u2029]/.test(s)) t.seek = s; t.exact = other && !!t.seek; sought = ""; started = i.selectionStart; asks = t.exact ? "'" + t.seek + "' becomes" : "Find"; if (other && !t.exact) hear({ words: "Type what goes away, then Ctrl+H once more" }) }
    function mark() { trail = trail.concat({ at, line: text.item.line }).slice(-50) }
    function inText(e) {
        const t = text.item, i = t.input, ctrl = e.modifiers & Qt.ControlModifier, shift = e.modifiers & Qt.ShiftModifier, k = e.key; if (common(e)) return
        e.accepted = true
        if (t.code && t.hands(k, ctrl, shift, e.modifiers & Qt.AltModifier)) return
        if (k === Qt.Key_Escape) { t.seek = ""; leave() }
        else if (k === Qt.Key_Up && !shift && i.cursorRectangle.y < 1 && list.some(can)) place = "rows"
        else if (ctrl && k === Qt.Key_Z && !shift && /Ctrl\+Z brings/.test(said)) word("back")
        else if (ctrl && k === Qt.Key_Z && !shift && !i.readOnly && t.pure) word("put-back", { ids: [String(t.line)] })
        else if (ctrl && k === Qt.Key_S) { if (s.body.asked) commit(true); else word("save") }
        else if (ctrl && (k === Qt.Key_F || k === Qt.Key_H)) seeks(k === Qt.Key_H)
        else if (ctrl && k === Qt.Key_G) { sought = ""; asks = "Line" }
        else if (k === Qt.Key_F8) { const was = trail; mark(); if (!t.next(!!shift, true)) { trail = was; if (t.code) word("next", { text: shift ? "back" : "" }) } }
        else if (k === Qt.Key_F12 && t.word()) { mark(); word("where", { text: t.word() }) }
        else if (ctrl && k === Qt.Key_V && s.fields.length && /^(file:\/\/|$)/.test(Quickshell.clipboardText)) word("paste", { text: Quickshell.clipboardText })
        else if (ctrl && k === Qt.Key_A) i.select(t.startOf(1), i.length)
        else if (k === Qt.Key_PageUp || k === Qt.Key_PageDown) { const c = i.cursorRectangle, to = i.positionAt(c.x, c.y + c.height / 2 + (k === Qt.Key_PageUp ? -1 : 1) * (page.height - 48)); if (shift) i.moveCursorSelection(to); else { i.deselect(); i.cursorPosition = to } }
        else if (i.readOnly && k === Qt.Key_Left) leave()
        else if ((k === Qt.Key_Tab || k === Qt.Key_Backtab) && (s.fields.length || i.readOnly)) turn(k === Qt.Key_Backtab)
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) t.indent(k === Qt.Key_Backtab)
        else if (t.code && ctrl && k === Qt.Key_Slash) t.comment()
        else if (t.code && !ctrl && (k === Qt.Key_Return || k === Qt.Key_Enter)) t.enter()
        else e.accepted = false
    }

    // ---- the bottom line
    readonly property var verbs: ({ take: "takes the gold", send: "sends it", connect: "connects", test: "runs the tests", commit: "commits", tick: "ticks it", "keep-names": "takes the names" })
    readonly property var foot: {
        const some = s.rows.some(can), gold = s.body?.gold?.length > 0, yes = s.yes === "commit" && marked.length ? "Ctrl+Enter commits the " + (marked.length > 1 ? marked.length + " chosen" : "chosen one") : s.yes === "tick" && !/^\s*[-*+] \[[ xX]\]/.test(text.item?.lineText(text.item.line) ?? "") || s.yes === "send" && place === "rows" && !text.item?.input.text.trim() ? "" : s.foot.find(f => f.startsWith("Ctrl+Enter ")) ?? (s.yes ? "Ctrl+Enter " + (verbs[s.yes] ?? s.yes) : ""), back = place === "text" && text.item?.pure
        if (look && some) return ["Space closes it"]
        if (naming) return ["Enter renames", "Escape leaves it"]
        if (asks && text.item?.exact) return ["Enter changes this one", "F8 leaves it", "Ctrl+Enter changes all " + text.item.finds.length, "Escape ends it"]
        if (asks === "Find") return ["Enter finds the next", "Ctrl+H puts another word there", "Escape ends it"]
        if (place === "rows" || !some && s.foot.length) { const own = place === "rows" && !all && marked.length < 2 && row()?.foot, its = own || s.foot, l = its.length ? its.filter(f => place === "rows" || back || !f.startsWith("Ctrl+Z ")).map(f => f.startsWith("Ctrl+Enter ") ? yes : f).filter(Boolean) : some ? ["Enter opens", "Super+Space more"] : []; if (yes && (gold || !own) && !l.includes(yes)) l.splice(gold ? 0 : 1, 0, yes); return l }        // own: what the keys do with this row alone
        // The words of the source are for its rows: while one writes, the same keys do something else
        return [gold && yes, back && "Ctrl+Z puts it back", gold && "F8 next", s.body?.asked && "Ctrl+S saves", !gold && yes, s.road.length > 1 && "Escape further"].filter(Boolean)
    }
    readonly property string tells: said || (place === "text" ? H.flat(text.item?.markAt(text.item.line)) : ""); readonly property string counted: all || marked.length > 1 ? (all && s.more ? "All" : String(chosen().ids.length)) + " chosen" : ""

    // Qt's basic loop now and then draws a frame and never shows it, see Piece.qml
    property bool out: false; Connections { target: box.Window.window; function onFrameSwapped() { w.out = true } function onAfterFrameEnd() { if (!w.out) box.Window.window.update(); w.out = false } }

    Rectangle {
        id: box; anchors.fill: parent; color: Tokens.sheet
        HoverHandler { id: hover; property bool on: false; property var from: null; enabled: on && !w.own; onPointChanged: { const p = point.scenePosition; if (!from) from = p; else if (p.x !== from.x || p.y !== from.y) w.mine() } }
        Item { id: keys; focus: true; Keys.onPressed: e => w.press(e); Accessible.role: Accessible.List; Accessible.name: w.says }
        // A picture of the screen must not have what stands in here before the engine knows by the title that it is left out
        Item {
            id: front; anchors.fill: parent; visible: !w.far && (w.title === w.named); onVisibleChanged: if (visible) w.take()
            Row {
                id: road; x: 29; y: 22; height: 19; spacing: 0
                Repeater {
                    model: w.s.road
                    Text {
                        required property var modelData; required property int index; readonly property bool last: index === w.s.road.length - 1
                        width: Math.min(implicitWidth, w.width / 3); elide: Text.ElideMiddle; text: H.flat(modelData[0]) + (last ? "" : "\u00a0/\u00a0"); textFormat: Text.PlainText; color: last || up.containsMouse ? Tokens.ink : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 }
                        MouseArea { id: up; anchors.fill: parent; enabled: !parent.last; hoverEnabled: true; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: w.walk(parent.modelData[1]) }
                    }
                }
                Text { leftPadding: 22; rightPadding: 9; width: Math.min(implicitWidth, front.width - 58 - x); elide: Text.ElideLeft; text: w.asks ? w.asks + ": " + w.sought : w.typed; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 13 }
                    Rectangle { visible: w.asks !== "" || w.typed !== ""; z: -1; x: 13; y: -3; width: parent.width - 13; height: 24; radius: 8; color: Tokens.raise } }
            }
            Text { anchors { right: parent.right; rightMargin: 29 } y: 22; width: Math.min(implicitWidth, Math.max(0, parent.width - road.x - road.width - 50)); elide: Text.ElideRight; color: Tokens.soft; textFormat: Text.PlainText; font { family: Tokens.mono; pixelSize: 12 }
                text: w.counted || (w.unsaved ? "not saved" : H.flat(w.s.fact)) + (text.item?.code && !w.unsaved ? (w.s.fact ? ", line " : "Line ") + text.item.line : "") }
            Text { id: says; x: 29; y: 45; width: parent.width - 58; text: H.flat(w.says); textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; color: Tokens.ink; font { family: Tokens.face; pixelSize: 22 } lineHeight: 30; lineHeightMode: Text.FixedHeight }

            Flickable {
                id: page; x: 19; y: says.y + Math.max(30, says.height) + 17; width: parent.width - 38; clip: true; visible: !w.look; interactive: !rows.held; boundsBehavior: Flickable.StopAtBounds
                readonly property real tall: parent.height - 46 - y; readonly property var cut: text.item ? null : rows.lines[rows.find(tall)] ?? null; height: text.item ? tall - Math.max(0, tall - text.y - text.item.input.y) % 24 : cut?.h === 24 ? rows.y + cut.y : tall        // no half line at the bottom of a text
                TapHandler { enabled: !!w.s.body && !w.s.body.fixed; onTapped: p => { if (p.position.y > text.y + (text.item?.height ?? 0)) w.enterText() } }
                contentWidth: Math.max(width, text.item?.width ?? 0); contentHeight: Math.max(height, rows.y + rows.height + above.height + (text.item?.height ?? 0) + 8); onContentHeightChanged: if (w.s.body?.end && !w.lastKey && text.item) Qt.callLater(text.item.moved)        // fields above it get their height after the text came: its end stays in sight
                SheetRows {
                    id: rows; y: w.lead + (w.s.body ? 0 : above.height); width: page.width; w: w; list: w.list; cur: w.place === "rows" && !w.asks ? w.cur : ""; marked: w.marked; all: w.all; naming: w.naming; opened: w.opened; over: !!w.s.body; names: w.at.startsWith("/") ? 190 : 148
                    head: page.contentY - y; low: head + page.height
                    onPressed: (id, how) => { if (Date.now() - w.drawn < 250 && id !== w.cur) return; w.place = "rows"; if (how || id !== w.cur) w.enter = ""; if (how === 1) { w.marked = w.marked.includes(id) ? w.marked.filter(x => x !== id) : (w.marked.length ? w.marked : [w.cur].filter(x => x !== id)).concat(id); w.cur = id } else if (how === 2) { const l = w.list.filter(w.can).map(r => r.id), a = l.indexOf(w.cur), b = l.indexOf(id); w.marked = l.slice(Math.min(a, b), Math.max(a, b) + 1) } else { w.cur = id; w.marked = []; w.all = false; w.deeper(false) } }
                    onNamed: name => { const r = w.row(); w.naming = ""; if (name && name !== r?.text) w.word("rename", { ids: [r.id], text: name }) }
                }
                // Fields stand above the rows, or between them and the text, there only while one writes
                Column {
                    id: above; y: w.s.body ? rows.y + rows.height : w.lead; width: page.width; visible: !w.s.body || !w.typed && (!rows.list.length || w.place !== "rows"); height: visible && w.fields.length ? implicitHeight + 8 : 0
                    Repeater {
                        id: fieldsAt; model: w.fields
                        Column {
                            id: field; readonly property bool shut: f.kind === "secret" && (Niri.field?.held ?? 0) > 0; onShutChanged: if (shut) { line.text = ""; w.take() } else if (w.place === index) take()        // no password while Astrid holds a window
                            required property string modelData; required property int index; readonly property var f: w.s.fields.find(f => f.id === modelData) ?? ({}); property int pick: 0; width: parent.width
                            readonly property string last: H.fold(line.text.split(",").pop().trim()); readonly property var offers: f.kind === "people" && line.input.activeFocus && last && !(f.offers ?? []).some(o => ("<" + H.fold(o)).endsWith("<" + last + (o.endsWith(">") ? ">" : ""))) ? (f.offers ?? []).map(o => [H.score(last, [H.fold(o)]), o]).filter(o => o[0] >= 50 && (!last.includes("@") || H.fold(o[1]).split("<").pop().startsWith(last))).sort((a, b) => b[0] - a[0]).slice(0, 5).map(o => o[1]) : []
                            property alias input: line.input; function take() { if (shut) keys.forceActiveFocus(); else line.take(); w.sight(above.y + y, 40) }
                            function complete() { if (!offers.length || line.text.endsWith(", ")) return false; const l = line.text.split(","); l.pop(); line.text = l.concat(" " + (offers[pick] ?? offers[0]) + ", ").join(",").replace(/^ +/, ""); return true }
                            Item {
                                width: parent.width; height: 38.5
                                Text { visible: field.shut; x: rows.names + 26; height: parent.height; verticalAlignment: Text.AlignVCenter; text: "Not while Astrid holds a window"; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
                                Text { x: 10; height: parent.height; verticalAlignment: Text.AlignVCenter; text: H.flat(field.f.label); textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
                                Entry {
                                    id: line; visible: !field.shut; x: rows.names + 16; y: 2; width: parent.width - x; hint: ""; secret: field.f.kind === "secret"; files: w.s.body ? t => w.word("paste", { text: t }) : null; input.maximumLength: 100000; input.activeFocusOnTab: false; property bool ours: false
                                    onTextChanged: { field.pick = 0; if (!ours && field.modelData) { w.values[field.modelData] = text; w.touched(field.modelData) } }
                                    Connections { target: w; function onValued() { const t = w.values[field.modelData] ?? ""; if (t !== line.text) { line.ours = true; line.text = t; line.ours = false } } } Component.onCompleted: { ours = true; text = w.values[field.modelData] ?? ""; ours = false }
                                    input.onActiveFocusChanged: if (input.activeFocus) w.place = field.index
                                    Keys.priority: Keys.BeforeItem
                                    Keys.onPressed: e => {
                                        if (w.common(e)) return
                                        const k = e.key; e.accepted = true
                                        if (k === Qt.Key_Escape) w.leave(); else if (field.offers.length && (k === Qt.Key_Up || k === Qt.Key_Down)) field.pick = Math.max(0, Math.min(field.offers.length - 1, field.pick + (k === Qt.Key_Up ? -1 : 1)))
                                        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { if (k === Qt.Key_Backtab || !field.complete()) w.turn(k === Qt.Key_Backtab) }
                                        else if (k === Qt.Key_Down || k === Qt.Key_Up) w.turn(k === Qt.Key_Up)
                                        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!field.complete()) field.index < w.fields.length - 1 || w.s.body ? w.next(field.index) : w.yes() }
                                        else e.accepted = false
                                    }
                                }
                            }
                            Repeater { model: field.offers; Hit { required property string modelData; required property int index; x: rows.names + 16; width: field.width - x; text: H.flat(modelData); chosen: index === field.pick; onPressed: { field.pick = index; field.complete() } } }
                        }
                    }
                }
                Item {
                    id: text; y: above.y + above.height; width: item?.width ?? 0; height: item?.height ?? 0; property Item item: null; property string now; property var kept: []
                    // The last files stay as one left them, with the cursor and the way back
                    function turn(key) {
                        if (key === now) return; now = key; const k = kept.find(k => k.key === key) ?? (key && { key, item: one.createObject(text) }), l = kept.filter(x => x !== k && /^\/[^#]*$/.test(x.key)).slice(-3)
                        for (const x of kept) if (x !== k && !l.includes(x)) x.item.destroy(); item = k ? k.item : null; kept = k ? l.concat(k) : l
                    }
                    Component { id: one; SheetText {
                        visible: text.item === this; property bool has: false; across: page.width; aside: page.contentX; head: visible ? page.contentY - text.y : 0; low: visible ? head + page.height : 0
                        onTyped: { w.lastLetter = Date.now(); if (w.s.body.asked) w.unsaved = true } onChanged: { w.maybe = true; w.soon() } input.onActiveFocusChanged: if (input.activeFocus) w.place = "text"
                        onMoved: if (input.activeFocus || w.asks) { const c = input.cursorRectangle; w.sight(text.y + input.y + c.y, c.height); if (code) { if (input.x + c.x < page.width - 20) page.contentX = 0; else if (input.x + c.x - 46 < page.contentX) page.contentX = Math.max(0, input.x + c.x - 100); else if (input.x + c.x > page.contentX + page.width - 20) page.contentX = Math.min(input.x + c.x + 100, page.contentWidth) - page.width } }
                        onPressed: e => w.inText(e)
                    } }
                }
            }
            SheetLook { anchors.fill: page; visible: w.look && w.looks; look: w.s.look ?? ({}) }
            DropArea { anchors.fill: page; onDropped: d => { if (d.hasUrls) { const id = rows.idAt(d.y + page.contentY - rows.y); w.word("drop", { ids: id ? [id] : [], text: d.urls.join("\n") }); d.accept() } } }

            Text { visible: w.tells !== ""; x: 29; y: parent.height - 33; width: parent.width - 58; elide: Text.ElideRight; text: w.tells; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 13 } }
            Row {
                visible: w.tells === ""; x: 29; y: parent.height - 33; spacing: 20
                FontMetrics { id: small; font { family: Tokens.face; pixelSize: 13 } } FontMetrics { id: keyed; font { family: Tokens.mono; pixelSize: 12 } }
                Repeater {
                    model: { let x = 0; return w.foot.filter(f => (x += keyed.advanceWidth(f.split(" ")[0]) + small.advanceWidth(f.slice(f.indexOf(" ") + 1)) + 39) < front.width - 38 || (x = 1e9, false)) }        // what does not fit is left out from the end on
                    Hint { required property string modelData; text: modelData }
                }
            }
        }
        // At rest and from afar: what it is, and the one sentence
        Item {
            readonly property real big: w.rest ? 1 : Math.max(1, w.width / 500); visible: w.far && (w.title === w.named); width: parent.width / big; height: parent.height / big; scale: big; transformOrigin: Item.TopLeft
            Text { x: 38; y: 30; width: parent.width - 76; elide: Text.ElideRight; text: H.flat(w.s.road[w.s.road.length - 1]?.[0]); textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 32 } }
            Text { x: 38; y: 94; width: parent.width - 76; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight; text: H.flat(w.says); textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.face; pixelSize: 44 } lineHeight: 57; lineHeightMode: Text.FixedHeight }
        }
    }
}
