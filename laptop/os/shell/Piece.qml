import QtQuick
import Quickshell
import "language.js" as L
import "tables.js" as Tables
import "hits.js" as H
import "parts"

// One card: its window, the text of its piece, what was typed into it, and two ways to draw it. view.qml brings the readings and speaks with the keeper
FloatingWindow {
    id: w
    property var view; property string name; property bool called: false      // called: it was in the middle once, or was opened by name
    title: name; color: Tokens.glass ? "transparent" : Tokens.sheet; surfaceFormat.opaque: false; visible: piece !== null && free && (!box || ours); implicitWidth: called ? 760 : 500; implicitHeight: called ? tall : 466
    minimumSize: Qt.size(320, 200); maximumSize: wide ? Qt.size(760, tall) : Qt.size(500, 466)
    // A window that opens within a second of a click into another card would take that card's place
    property bool free: false; readonly property bool quiet: called || !view.touched.running; onQuietChanged: if (quiet && piece) free = true
    function come() { if (free) return; if (called) fit(); free = quiet }
    onFreeChanged: refresh()

    // ---- a piece with a page: its window is that of the box, another process. Ours is only a place for it as long as there is none, and stays until the other one is there
    property bool ours: false; property string place; property var ill: []       // what stands in the place; what is wrong in the page
    function stands(is, wrong) { place = is; ill = wrong ?? []; if (is) { if (!ours && !was?.middle) called = false; ours = true } sent = ""; refresh() }
    // What takes the place of a window gets its home, and the middle if that is where it was
    property var was: null
    onThingChanged: {
        if (!thing) return
        const next = was && was.id !== thing.id; if (next && was.home !== thing.home) Niri.act("Field", { what: "home", id: thing.id, to: was.home }); if (next && was.middle && !middle) Niri.act("FocusWindow", { id: thing.id })
        was = { id: thing.id, home: next ? was.home : thing.home, middle: next ? was.middle : middle }; if (id === its) aside.restart()
    }
    Timer { id: aside; interval: 150; onTriggered: if (w.id === w.its && !w.place) w.ours = false }        // while something stands in the place, the window of the box is one that is just leaving

    // ---- what it is
    property string text; property var piece: null; property var typed: ({}); property bool open: false       // open: still being written
    property string base; property bool mending: false; property bool stopped: false; property string byHand       // the text before a change; one try is under way; what is wrong with a file saved by hand
    property var told: ({}); property bool fades: false; property string foot
    readonly property var parts: piece?.parts ?? ({}); readonly property bool box: boxed(piece, text)
    function boxed(p, t) { return p !== null && (p.root || /^\s*root\s*=\s*(\w+)/m.exec(t)?.[1]) === "Box" }       // also one whose first line has a mistake: the keeper starts it all the same, and its strip says so
    readonly property var tops: kids("root"); readonly property var flat: (piece?.order ?? []).filter(n => kind(n) !== "Row")
    readonly property var figures: ["Stat", "Time", "Timer", "Hours", "Progress", "Trend", "State", "Chart", "Table", "Lines", "List", "Picture"]
    // While it is written nothing stands below a line that has not come: what stands never moves
    readonly property var done: { const i = open ? flat.findIndex(n => !kind(n)) : -1; return i < 0 ? flat : flat.slice(0, i) }
    readonly property string lead: done.find(n => figures.includes(kind(n))) ?? (done.length < flat.length ? undefined : flat.find(n => !/^(Button|Link|)$/.test(kind(n)))) ?? ""      // the first figure
    readonly property string next: flat.find(n => /^(Button|Timer|Hours)$/.test(kind(n))) ?? ""       // the next thing to press
    readonly property var resting: !lead ? [] : [lead].concat(done.filter(n => n !== lead && !/^(Button|Link|)$/.test(kind(n))))
    function kind(n) { return parts[n]?.part ?? "" }
    function kids(n) { return parts[n]?.kids ?? [] }
    function does(n) { return parts[n]?.does ?? "" }
    function wrong(n) { return open ? "" : mending ? "Being put right" : stopped ? n === flat.find(k => !kind(k)) ? "Not finished" : "" : "This part could not be made" }
    function calm(n) { return /^(Field|Choice|Slider|Progress|Link)$/.test(kind(n)) || kind(n) === "State" && n !== lead }
    function gap(n) { const i = tops.indexOf(n); return i < 1 ? 0 : calm(n) && calm(tops[i - 1]) ? 0 : 24 }

    function show(t, values) {       // from the keeper: its file, or the same with other values
        const now = t === text ? piece : L.read(t, Tables.T, false); typed = Object.assign({}, values, waiting); byHand = ""
        if (now !== piece && now.faults.length) {
            view.send({ do: "keep", name, faults: now.faults })
            if (piece && !piece.faults.length) { const [, says, line] = now.faults[0]; byHand = (line ? "Line " + line + ": " : "") + says; return refresh() }      // saved by hand with a mistake: the last good one stays
        }
        fades = piece !== null; if (piece && !box) ours = true; text = t; piece = now; open = mending = stopped = false; refresh(); come()
    }
    function draw(kind, t, still, cut) {  // from Astrid, as she writes it
        if (!open) base = text
        const change = kind === "change", had = typed, made = change ? L.merge(base, still ? t.slice(0, t.lastIndexOf("\n") + 1) : t) : null, now = made ? made.text : t
        const next = L.read(now, Tables.T, still); if (still && change && (box || boxed(next, now))) return       // another window, or another page in it: at once, when all of it is there
        fades = true; if (piece && !box) ours = true; open = still; byHand = ""; text = now; piece = next
        if (!still) {
            if (change) typed = L.meets(base, t, had, Tables.T)
            if (made && !cut) piece.faults = piece.faults.concat(made.lost)
            stopped = !!cut; mending = !cut && !mending && piece.faults.length > 0; if (mending) late.restart()
            text = piece.text; view.send({ do: "keep", name, text, values: typed, faults: piece.faults })
        }
        refresh(); come()
    }
    Timer { id: late; interval: 30000; onTriggered: w.mending = false }
    function undo() { commit(); view.send({ do: "undo", name }) }
    function edit() { Niri.spawn(["gio", "open", Quickshell.env("HOME") + "/Pieces/" + name + ".piece"]) }
    // The back: what is wrong first, then each figure with where it comes from and each button with what it does
    function behind() {
        if (!piece) return []
        const e = env(), of = n => H.flat(parts[n]?.label || ({ root: "The piece", page: "The page" }[n] ?? n))
        return piece.faults.concat(ill).map(([n, says, line]) => ({ of: of(n), says: H.flat(says), more: line ? "Line " + line : "", wrong: true })).concat(L.back(piece, Tables.T, e).map(b => b.does !== undefined
            ? { of: H.flat(b.says || (kind(b.of) === "Table" ? "A pressed row" : b.of)), says: H.flat(b.does), more: cap(b.asks) }
            : { of: H.flat(b.says || b.of), says: H.flat([cap(b.source), b.every].filter(Boolean).join(", ")), more: H.flat([b.sum, b.at ? view.now - b.at < 10 ? "read just now" : "read " + ago(view.now - b.at) : ""].filter(Boolean).join(", ")) }))
    }

    // ---- values: each part gets what it draws, and only when that is another than before
    property var slots: []; property var waiting: ({}); property string sent; property string given; property var keys: ({}); property int beat: 0      // beat: seconds until something in it changes by itself, 0 = never
    function env() { return { read: view.read, typed, now: view.now, pace: how === "rest" || Date.now() / 1000 - looked < 2 ? view.slow : 0 } }      // just called: what was read at the slow pace is not old, the next reading is on its way
    function enter(s) { slots.push(s); give(s, env()) }
    function leave(s) { slots = slots.filter(x => x !== s) }
    function give(s, env) {
        const at = flat.indexOf(kind(s.name) === "Row" ? kids(s.name)[0] : s.name), d = parts[s.name] && (s.d.part || at < done.length + (kind(s.name) === "Row")) ? L.shown(piece, s.name, env) : { part: "" }
        if (d.old) d.ago = ago(d.old); d.old = !!d.old
        d.instead = d.need || (d.silent ? "No reading: " + d.silent : "")       // stands in the place of the value. Never a 0
        // One reason for several parts is said once, where the eye comes first. A Field says it itself
        const all = s.rest ? resting : flat, i = all.indexOf(s.name), known = t => slots.some(x => x.rest === s.rest && x.why === t && all.indexOf(x.name) < i)
        s.why = d.instead || (d.no ?? ""); if (s.why && d.part !== "Field" && known(s.why)) d.no ? d.known = true : d.instead = "–"
        if (d.part === "Chart" && !d.label) d.label = L.heading(parts[s.name].cols[1].name)
        if (d.label === name) d.label = ""       // the title says it already
        if (d.part === "Trend") keep(s.name, d)
        const is = JSON.stringify(d); if (s.is !== is) { s.is = is; s.d = d }
    }
    readonly property bool light: Tokens.light; onLightChanged: if (box) refresh(); readonly property bool glass: Tokens.glass; onGlassChanged: if (box) refresh()
    function refresh() {
        if (!piece) return
        view.now = Date.now() / 1000; const e = env(); slots.sort((a, b) => flat.indexOf(a.name) - flat.indexOf(b.name)); for (const s of slots) if (s.rest === rest) give(s, e)
        foot = byHand || (piece.root ? H.flat(L.shown(piece, "root", e).foot) : "")
        if (box) { const d = L.shown(piece, "root", e), foot = H.flat(told.root || byHand || (piece.faults.length || ill.length ? mending ? "Being put right" : "Something in it does not work. Source says what" : d.need || d.silent && "No reading: " + d.silent)), is = JSON.stringify([d.gives, foot, light, glass]); if (is !== given) { given = is; view.send({ do: "gives", name, values: d.gives, foot, light, glass }) } }
        const seen = slots.filter(s => s.rest === rest).map(s => s.d); beat = seen.some(d => d.running) ? 1 : Object.keys(keys).length ? 5 : seen.some(d => d.until > 0) ? 60 : 0
        tell(e); view.pace()
    }
    // What it wants to have read, and where it stands
    function tell(e) {
        const reads = L.wants(piece, e), alerts = L.alerts(piece, e), waits = box && place !== "", is = JSON.stringify([how, reads, alerts, waits]); keys = {}; for (const r of reads) keys[r.key] = r
        if (is !== sent && (free || box)) { sent = is; view.send({ do: "seen", name, how, reads: reads.map(r => ({ key: r.key, source: r.source, args: r.args, typed: r.typed, every: r.every })), alerts, waits }) }
    }

    // The past of each Trend, while somebody sees it: [when, how much]. A look that failed and a time nobody saw are gaps
    property var pasts: ({})
    function keep(n, d) {
        const p = pasts[n] ?? (pasts[n] = []), last = p[p.length - 1]
        if (!d.at || last && last[0] >= d.at) return
        if (last && d.pace && d.at - last[0] > 3 * Math.max(d.pace, p.pace)) p.push([last[0] + 0.001, null])       // it is read more seldom at rest: the slower of the two paces counts
        p.pace = d.pace; p.push([d.at, d.value]); while (p.length > 500 || p.length > 2 && p[1][0] < d.at - d.minutes * 60) p.shift()
        d.last = p.length
    }
    function trace(n, d) {
        const p = (pasts[n] ?? []).filter(q => q[0] >= d.at - d.minutes * 60), all = p.map(q => q[1]).filter(v => v !== null), say = v => H.flat(L.say(v, d.raw, view.now))
        if (all.length < 2) return { points: [], top: "", low: "" }
        const s = span(all); return { points: p.map(q => [1 - (d.at - q[0]) / (d.minutes * 60), s.at(q[1])]), top: say(s.top), low: say(s.low) }
    }
    // How high each value of a line stands, 0 to 1: from 0 up, unless all is far away from 0, for a temperature would be a straight line
    function span(values) {
        const all = values.filter(v => v !== null), top = Math.max(...all, -1e300), least = Math.min(...all, 1e300), far = least < 0 || least > top * 0.6 && top > least, floor = far ? least - (top - least) * 0.1 : 0
        return { top, low: far ? least : 0, at: v => v === null ? null : (v - floor) / (top - floor || 1) }
    }

    // ---- what the person does
    property bool armed: false        // a card that has just appeared under the pointer does nothing yet
    Timer { id: arm; interval: 700; onTriggered: w.armed = true }
    function fix(n, row, which) { return piece ? L.act(piece, n, env(), row, which) : null }
    function press(n, row) { return piece && row ? H.flat(L.press(piece, n, env(), row)) : "" }
    function act(n, row, which) { order(n, fix(n, row, which)) }
    function order(n, a) {
        if (!armed && !box || !a) return
        if (a.no) return say(n, a.no)
        commit(); if (!view.send({ do: "act", name, at: n, action: a.action, args: a.args, typed: a.typed ?? {}, shows: a.action === "ask" ? shows() : undefined })) say(n, "That did not work. Try again")
    }
    // What stands in the card, as text: it goes along when a button asks Astrid
    function shows() {
        const e = env()
        return flat.map(n => { const d = L.shown(piece, n, e), much = d.need || d.silent || [d.figure, d.unit].filter(Boolean).join(" ") + (d.of ? " of " + d.of : "") || d.words || (d.value ?? "")
            return [[d.label, String(much)].filter(Boolean).join(": "), (d.columns ?? []).map(c => c.title).join(" | "), ...(d.rows ?? []).map(r => r.cells ? r.cells.join(" | ") : (r.name ? r.name + ": " : r.done ? "Done: " : "") + r.words)].filter(Boolean).join("\n") }).filter(Boolean).join("\n").slice(0, 8000)
    }
    function acts(n) { if (does(n)) { soon.of = n; soon.start() } }
    Timer { id: soon; property string of; interval: 60; onTriggered: w.act(of) }      // a hand on a slider: the last value of a moment is enough
    property var hers: ({})        // whether a file was chosen while Astrid held a window: then it may be her choice
    function set(n, value) { typed = Object.assign({}, typed, { [n]: value }); waiting[n] = value; pause.restart(); refresh() }
    function commit() { pause.stop(); for (const n in waiting) if (view.send({ do: "chose", name, at: n, value: waiting[n], held: hers[n] })) delete waiting[n] }      // what the keeper did not hear is told again when it is back
    Timer { id: pause; interval: 250; onTriggered: w.commit() }
    property string lately       // the part that spoke last. What was taken back is said there, and nothing else goes on saying that it was done
    function say(n, words, undone) { lately = n || lately; told = Object.assign({}, undone ? {} : told, { [lately]: cap(H.flat(words)) }); hush.restart(); if (box) refresh() }
    Timer { id: hush; interval: 6000; onTriggered: { w.told = {}; if (w.box) w.refresh() } }

    // ---- where it stands: in the middle, at rest and in sight, or where nobody sees it
    readonly property var both: Niri.windows.filter(x => x.app_id === "astrid-piece" && x.title === name); readonly property int mine: both.find(x => x.pid === Quickshell.processId)?.id ?? -1; readonly property int its: both.find(x => x.pid !== Quickshell.processId)?.id ?? -1
    readonly property int id: (box && !place ? [its, mine] : [mine, its]).find(i => i >= 0) ?? -1
    readonly property var flare: Niri.field?.flares.find(x => x.things.some(t => t.id === id)) ?? null
    readonly property var thing: flare?.things.find(t => t.id === id) ?? null
    readonly property bool middle: !flare || flare.middle.includes(id); readonly property bool near: (Niri.field?.distance ?? 0) === 0
    readonly property bool covered: !middle && near && (flare.wide || flare.things.some(t => flare.middle.includes(t.id) && t.rect.width >= flare.rect.width - 1 && t.rect.height >= flare.rect.height - 1))
    readonly property bool there: (box && !ours ? its >= 0 && (flare !== null || !Niri.field) : visible) && !(flare && near && !Niri.workspaces.find(x => x.id === flare.workspace)?.is_active)
    readonly property string how: view.locked || !there || covered ? "away" : middle && near && (!box || flare || !Niri.field) ? "middle" : "rest"       // a box that waits starts when it is called, not when its place is new
    onHowChanged: { refresh(); if (how !== "middle") grow.restart() }
    // The engine says that it is in the middle. Until it says anything of a new window, "how" is only a guess
    readonly property bool eyes: how === "middle" && (flare?.middle.includes(id) ?? false); onEyesChanged: { if (eyes) called = true; looked = Date.now() / 1000; refresh() }
    // A timer in it rang, and nobody has looked at it since
    property real looked: 0; readonly property bool rang: how !== "middle" && Object.values(typed).some(v => (v?.rang ?? 0) > Math.max(looked, view.now - 43200))
    // The size it has decides how it is drawn: the engine asks for the small one at rest. In the middle it is small only until the large one comes
    readonly property bool rest: width < 560 && !(middle && slow.gone)
    Timer { id: slow; property bool gone: false; running: w.middle && w.width < 560; interval: 600; onTriggered: gone = true; onRunningChanged: if (running) gone = false }
    onRestChanged: { if (!rest) { front.active = true; front.forceActiveFocus() } armed = false; arm.restart(); refresh() }
    // As high as what is in it. While it is written the height waits, and a moment longer, so that it moves once
    property int tall: 466; readonly property int wants: Math.min(front.item?.wants ?? 466, (screen?.height ?? 1067) - 83)
    onWantsChanged: grow.restart(); onOpenChanged: grow.restart(); onCalledChanged: if (called) { front.active = true; fit(); if (visible) widen.start(); else wide = true }
    Timer { id: grow; interval: 120; onTriggered: if (!w.open) w.fit() }
    // In the middle it only grows, for its place there goes by its height, and what you read would jump when a row goes
    property string fitted
    function fit() { front.item?.settle(front.item); tall = Math.max(466, wants, how === "middle" && fitted === text ? tall : 0); fitted = text }
    // On the whole screen it is drawn larger, up to twice
    readonly property real big: width > 760 ? Math.max(1, Math.min(2, width / 760, height / tall)) : 1
    // At the first call it grows two frames later: until then the frames of the old size are out
    property bool wide: false; Timer { id: widen; interval: 40; onTriggered: w.wide = true }
    onMaximumSizeChanged: sheet.Window.window?.update()       // the engine hears of it with the next frame only
    // Qt's basic loop now and then draws a frame and never shows it. Its buffer stays, and what is drawn next after a new size would stand cut off in the old one
    property bool out: false
    Connections { target: sheet.Window.window; function onFrameSwapped() { w.out = true } function onAfterFrameEnd() { if (!w.out) sheet.Window.window.update(); w.out = false } }

    // ---- for all parts
    function cap(t) { return t ? t[0].toUpperCase() + t.slice(1) : "" }
    function ago(s) { return s < 90 ? Math.round(s) + " s ago" : s < 5400 ? Math.round(s / 60) + " min ago" : s < 129600 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " days ago" }
    function url(path) { return "file://" + path.split("/").map(encodeURIComponent).join("/") }
    function reveal(item, y, h) { front.item?.reveal(item, y, h) }
    function go(forward) { front.item?.go(forward) }

    Rectangle {
        id: sheet; anchors.fill: parent; color: Tokens.sheet
        PointHandler { acceptedButtons: Qt.AllButtons; onActiveChanged: w.view.touched.restart() }
        Text { x: 28; y: 22; width: parent.width - 56; visible: w.rest; elide: Text.ElideRight; text: w.name; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.face; pixelSize: 28; letterSpacing: -0.3 } }
        Rest { visible: w.rest && !w.box; card: w; small: (w.thing?.zoom ?? 1) < 0.5; x: 28; y: 72; width: parent.width - 56; height: parent.height - y - 20 }
        Loader { id: front; y: w.big > 1 ? Math.max(0, (parent.height - w.tall * w.big) / 2) : 0; width: w.rest ? 760 : parent.width / w.big; height: (parent.height - y) / w.big; scale: w.big; transformOrigin: Item.TopLeft; active: false; visible: !w.rest; enabled: visible; focus: true; sourceComponent: w.box ? asPlace : asCard }
        Component { id: asCard; Front { card: w; focus: true } }
        Component { id: asPlace; Place { card: w; focus: true } }
        Place { visible: w.rest && w.box; card: w; rest: true; anchors.fill: parent }
        // At rest, until it is first called, the engine itself draws a gold line above it: one is enough
        Rectangle { visible: w.rang && (w.called || !w.rest); width: parent.width; height: w.rest ? 6 : 3; color: Tokens.gold }
    }
    Component.onCompleted: arm.start()
}
