//@ pragma ShellId astrid-world
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "hits.js" as H

// The picture of the world: this computer among all others, on a ground that shows only what they have heard. A process of its own: World.qml in the shell starts it, passes the keys on to it and asks whether it still answers. It ends a minute after somebody left.
// Everything it shows comes from the store, the clerk of the sheets (which machines are on) and the shell (who is in here). It changes nothing: Enter opens a sheet, Delete asks the shell to put somebody out
ShellRoot {
    id: v
    readonly property string folder: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid"
    property var world: ({ place: "", says: "", home: null, spots: [], hours: [] }); property bool has: false; property string silent: ""      // has: the store has answered; silent: it does not
    property var machines: []; property var who: ({ guests: [], inside: "" })
    property string on: ""; readonly property bool open: on !== "" && Niri.field?.distance === 2

    // ---- those it speaks with. Answers come in the order of the questions, so after a line that nobody can read it begins anew, and asks once more what is still open
    component Wire: Scope {
        id: wire
        property alias path: s.path; property bool on: true; property int pause: 250; property var waits: []; property var first: null; readonly property bool up: s.connected
        signal said(m: var); signal down()
        onOnChanged: s.connected = on; Component.onCompleted: s.connected = on
        function send(o) { if (s.connected) { s.write(JSON.stringify(o) + "\n"); s.flush() } }
        function ask(o, then) { waits.push({ o, then }); if (s.connected) send(o) }
        function renew() { s.connected = false }
        Socket {
            id: s
            parser: SplitParser { onRead: line => { let m; try { m = JSON.parse(line) } catch (e) { return wire.renew() } wire.pause = 250; const w = wire.waits.shift(); if (w) w.then(m); else wire.said(m) } }
            onConnectedChanged: if (connected) { if (wire.first) wire.send(wire.first); for (const w of wire.waits) wire.send(w.o) } else if (wire.on) again.restart(); else { wire.waits = []; wire.down() }
            onError: again.restart()
        }
        Timer { id: again; interval: wire.pause; onTriggered: if (wire.on && !s.connected) { wire.pause = Math.min(5000, wire.pause * 2); s.connected = true; restart() } }
    }
    readonly property string sock: Quickshell.env("ASTRID_WORLD_SOCK") || "/run/astrid/world.sock"      // the variable is for tests
    Wire { id: news; path: v.sock; on: v.open; first: ({ do: "open" }); onSaid: m => { if (m.error || !Array.isArray(m.spots)) return v.silent = H.flat(m.error) || v.dumb; v.silent = ""; v.world = m; v.came() } }
    Wire { id: store; path: v.sock; on: v.open; onDown: { v.under = false; v.have = null } }
    Wire { id: clerk; path: v.folder + "/sheets.sock"; on: v.open }
    readonly property string dumb: "What your devices heard can not be read right now"
    Timer { interval: 3000; repeat: true; running: v.open && (!v.has || !store.up || v.silent !== ""); onTriggered: if (v.silent) news.renew(); else v.silent = v.dumb }
    Wire {
        id: shell
        path: v.folder + "/world-view.sock"; first: ({ hello: Quickshell.processId })
        onSaid: m => {
            if (m.who) v.who = m.who
            if (m.stood && !v.stood) v.stood = m.stood
            if (typeof m.on === "string") { if (v.on !== m.on) v.on = m.on; else if (v.drawn) shell.send({ there: 1 }) }
            if (typeof m.show === "string") v.show(m.show)
            if (m.keys) for (const [k, mods, text, again] of m.keys) v.key(k, mods, text, again)
            if (m.ask) shell.send({ here: 1 })
        }
    }

    // ---- coming and going
    property bool drawn: false; property bool warm: false
    onOpenChanged: {
        drawn = placed = calm.done = false; leaving.running = !open
        if (open) { if (has) came(); clerk.ask({ do: "machines" }, m => v.machines = m.list ?? []) }
        else { warm = true; glide.complete(); stood = { x: ground.px, y: ground.py, mpp: ground.mpp, newest }; shell.send({ left: stood }); typed = day = ""; clear() }
    }
    Timer { id: leaving; interval: 60000; running: true; onTriggered: Qt.quit() }

    // ---- where one looks
    property var stood: null; property bool placed: false; property var view: ({ x: 0, y: 0, mpp: 3.4 })        // view: where the ground is, or is on its way to
    readonly property real newest: Math.max(0, ...world.spots.filter(s => s.kind === "device" && s.id !== "device/laptop").map(s => s.when ?? 0))
    function came() {
        has = true; have = null
        // The first picture holds everything that has a place. Then it opens where somebody left it, until something new came in, and if the devices can be read there
        if (!placed || !settled) { const left = stood?.newest === newest; if (left) jump(stood.x, stood.y, stood.mpp); if (!left || !readable()) hold(world.spots.filter(s => s.kind === "device" && s.at).map(s => s.at), 0); placed = true }
        look()
    }
    // Of the devices that have a place one at least is on the screen, and none stands under the words or behind the days
    function readable() { const l = everybody.filter(t => t.at), on = l.map(t => spots.plan.at[t.id]).filter(p => p && p.x > 0 && p.x < ground.width && p.y > 0 && p.y < ground.height); return !l.length || on.length > 0 && on.every(p => spots.seen(p.y) === 1) }
    readonly property bool settled: calm.done; Timer { id: calm; property bool done: false; interval: 700; running: v.drawn && !done; onTriggered: done = true }
    function jump(x, y, mpp) { glide.stop(); view = { x, y, mpp }; ground.px = x; ground.py = y; ground.mpp = mpp; look() }
    function go(x, y, mpp, ms) { mpp = Math.max(0.8, Math.min(3400, mpp ?? view.mpp)); if (!drawn) return jump(x, y, mpp); view = { x, y, mpp }; glide.stop(); zoom.from = Math.log2(ground.mpp); zoom.to = Math.log2(mpp); east.to = x; south.to = y; for (const a of [zoom, east, south]) a.duration = ms ?? 260; glide.start(); look() }
    ParallelAnimation { id: glide; NumberAnimation { id: east; target: ground; property: "px"; easing.type: Easing.OutCubic } NumberAnimation { id: south; target: ground; property: "py"; easing.type: Easing.OutCubic } NumberAnimation { id: zoom; target: v; property: "far"; easing.type: Easing.OutCubic } }
    property real far: 1; onFarChanged: if (glide.running) ground.mpp = 2 ** far
    // So far away and so placed that all of these are on the screen, with room for what stands on them
    function hold(l, ms) {
        const W = ground.width, H = ground.height; if (!W) return
        if (!l.length) return ms ? null : jump(0, 0, 3.4)
        let x = (Math.min(...l.map(p => p[0])) + Math.max(...l.map(p => p[0]))) / 2, y = (Math.min(...l.map(p => p[1])) + Math.max(...l.map(p => p[1]))) / 2, mpp = 3.4
        const room = { left: 300, right: W - 420, top: 330, low: H - 260 }
        for (let i = 0; i < 90; i++) {
            const s = { x, y, mpp, tilt: ground.lean(mpp) }, p = l.map(q => ground.where(q[0], q[1], 0, s)), a = Math.min(...p.map(q => q.x)), b = Math.max(...p.map(q => q.x)), c = Math.min(...p.map(q => q.y)), d = Math.max(...p.map(q => q.y))
            x += ((a + b) / 2 - (l.length > 1 && b - a > 60 ? (room.left + room.right) / 2 + 60 : W * 0.525)) * mpp * 0.7; y += ((c + d) / 2 - Math.min(room.low, H * 0.49)) * mpp * 0.7
            if ((b - a > room.right - room.left || d - c > room.low - room.top) && mpp < 3400) mpp *= 1.08
        }
        if (ms) go(x, y, mpp, ms); else jump(x, y, mpp)
    }

    // ---- the ground there. One question at a time: what was asked for is half a screen larger on each side, so most movements need none
    property bool under: false; property var have: null; property var names: []
    readonly property string words: H.flat(typed).slice(0, 200)
    function look() { Qt.callLater(looks) }
    function looks() {
        if (!open || !has || under || !ground.width) return
        const s = { x: view.x, y: view.y, mpp: view.mpp, tilt: ground.lean(view.mpp) }, level = Math.max(0, Math.min(4, Math.ceil(Math.log(8 * s.mpp / 44) / Math.log(5) - 0.001))), W = ground.width, H = ground.height, c = [[0, 110], [W, 110], [0, H - 100], [W, H - 100]].map(p => ground.under(p[0], p[1], s))
        const b = [Math.min(...c.map(p => p.x)), Math.min(...c.map(p => p.y)), Math.max(...c.map(p => p.x)), Math.max(...c.map(p => p.y))], q = { level, day, words }       // as it is now: when the answer comes, more may be typed
        if (have && have.level === level && have.day === day && have.words === words && b[0] >= have.box[0] && b[1] >= have.box[1] && b[2] <= have.box[2] && b[3] <= have.box[3]) return
        const w = (b[2] - b[0]) / 2, h = (b[3] - b[1]) / 2, box = [b[0] - w, b[1] - h, b[2] + w, b[3] + h].map(Math.round); under = true
        store.ask(Object.assign({ do: "ground", level, box }, day ? { day } : {}, words ? { words } : {}), m => { under = false; have = Object.assign({ box }, q); if (m.cells !== undefined) { ground.take(m); names = m.names; streets = m.m } look() })
    }
    // The ways of the chosen day are white, one for each device. Where no street is known those of all days stand in for them
    property var ways: []; property var trips: null; property int streets: 1
    onStreetsChanged: if (!streets && !trips) { trips = []; store.ask({ do: "ways" }, m => trips = m.ways ?? []) }
    readonly property var lines: (day ? ways : streets ? [] : trips ?? []).map(w => w.line)

    // ---- the day, and what is typed
    property string day: ""; property string told: ""
    onDayChanged: {
        const d = day; told = ""; ways = []; look(); point(); if (!d) return
        store.ask({ do: "about", id: "day/" + d }, m => { if (day === d) told = H.flat(m.says ?? m.error) })
        store.ask({ do: "ways", day: d }, m => { if (day !== d) return; ways = m.ways ?? []; const p = [].concat(...ways.map(w => w.line)); if (p.length && !p.some(q => { const s = ground.where(q[0], q[1], 0, Object.assign({ tilt: ground.lean(view.mpp) }, view)); return s.x > 0 && s.x < ground.width && s.y > 130 && s.y < ground.height - 130 })) hold(p, 260) })
    }
    function step(by) {
        if (day && days.at < 0) { const d = new Date(day + "T12:00"); d.setDate(d.getDate() + by); return day = Qt.formatDate(d, "yyyy-MM-dd") }        // older than the strip
        const at = days.at < 0 ? by < 0 ? 12 : -1 : days.at + by; day = at < 0 ? day : at > 13 ? "" : days.dateOf(at)
    }
    property string typed: ""; property var found: null
    onWordsChanged: {
        const q = words; look(); if (!q) { found = null; if (!mine || !spotOf(chosen)) clear(); return }
        store.ask({ do: "find", words: q }, m => { if (words !== q) return; found = { says: H.flat(m.says ?? m.error), spots: m.spots ?? [] }; mine = false; chosen = fitting[0] ?? ""; const s = spotOf(chosen); if (s?.at && !near(s.at)) go(s.at[0], s.at[1]) })
    }
    // What fits: what the store found, and machines, of which only this picture knows
    readonly property var fitting: { if (!found) return []; const q = H.fold(words), l = found.spots.map(s => s.id); return l.concat(everybody.filter(t => !l.includes(t.id) && q && H.fold(t.name).includes(q)).map(t => t.id)) }

    // ---- everything that stands here
    property int today: new Date().getDate(); SystemClock { precision: SystemClock.Hours; onDateChanged: v.today = new Date().getDate() }
    function isToday(t) { today; return !!t && new Date(t * 1000).toDateString() === new Date().toDateString() }
    function dayOf(t) { const d = new Date(t * 1000), n = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5); today; return n <= 0 ? "" : Qt.formatDate(d, n < 7 ? "dddd" : d.getFullYear() === new Date().getFullYear() ? "MMM d" : "MMM d, yyyy") }
    function age(t) { const d = dayOf(t), c = Qt.formatTime(new Date(t * 1000), "h:mm AP"); return d ? d + ", " + c : c + " today" }
    function does(g) {
        const what = H.brief(g.thing, 30), w = { shell: "is signed in here", chat: "reads a chat with Astrid", asks: "asks Astrid", lists: "looks at the list of devices", puts: "puts " + what + " out for good", empties: "puts everybody out", program: "uses a program here" + (what ? ": " + what : "") }[g.does || g.kind]
        return w ?? (g.does === "works" ? "works in " : "looks at ") + (what || "this computer")
    }
    function since(t) { return (dayOf(t) ? dayOf(t) + ", " : "") + Qt.formatTime(new Date(t * 1000), "h:mm AP") }
    // A machine and a device with the same name are one. Nothing else is ever joined
    readonly property var everybody: {
        const l = [], same = (a, b) => H.fold(a) === H.fold(b), rest = machines.filter(m => m && typeof m.name === "string")
        for (const s of world.spots) if (s.kind === "device") {
            const me = s.id === "device/laptop", name = H.flat(s.name).slice(0, 80) || "A device", m = me ? null : rest.find(m => same(H.flat(m.name), name))
            l.push({ id: s.id, name, at: s.at, me, on: me || !!m?.on || isToday(s.when), note: (m?.on ? "On now" + (s.when ? ", " : "") : "") + (s.when ? age(s.when) : m?.on ? "" : "No place yet"), to: "world:" + s.id, machine: m?.name })
        }
        if (!l.some(t => t.me)) l.push({ id: "device/laptop", name: "This computer", at: null, me: true, on: true, note: "" })
        for (const m of rest) { const name = H.flat(m.name).slice(0, 80); if (!l.some(t => same(t.name, name))) l.push({ id: "machine/" + name, name, at: null, on: !!m.on, note: m.on ? "On" : m.since ? "Off since " + (dayOf(m.since) || since(m.since)) : "Off", to: "ssh:" + m.name }) }
        // Who is in here by two ways is one, and says both
        who.guests.forEach((g, i) => {
            const name = H.flat(g.name).slice(0, 60); let t = l.find(t => !t.me && name && same(t.name, name)); if (!t) l.push(t = { id: "guest/" + (name || i), name: name || "Somebody", at: null })
            const all = (t.inside ?? []).concat(g); Object.assign(t, { inside: all, on: true, note: [...new Set(all.map(does))].map((w, i) => i ? w.replace("a program here", "a program") : w).join(" and ") + (all.some(g => g.kind === "program") ? "" : " since " + since(Math.min(...all.map(g => g.since)))) })
        })
        return l
    }
    // A place, a drive, a photo or a column has a mark only while it is chosen
    property var column: null
    function spotOf(id) { return everybody.find(t => t.id === id) ?? (column?.id === id ? column : null) ?? (found?.spots ?? []).concat(world.spots).find(s => s.id === id) ?? null }
    readonly property var things: { const s = chosen && !everybody.some(t => t.id === chosen) ? spotOf(chosen) : null; return everybody.map(t => found && !fitting.includes(t.id) ? Object.assign({}, t, { dim: true }) : t).concat(s?.at ? [{ id: s.id, name: H.flat(s.name).slice(0, 80), note: s.says ?? [H.flat(s.note).slice(0, 80), s.when ? age(s.when) : ""].filter(Boolean).join(", "), at: s.at, high: s.high, small: true, on: false }] : []) }

    // ---- what is chosen, and by whom: what the picture chose by itself is no step for Escape
    property string chosen: ""; property bool mine: false
    readonly property var guest: everybody.find(t => t.id === chosen && t.inside) ?? null; readonly property bool alone: !!guest?.inside.every(g => g.id)      // whether this one can be put out alone (Facts.out)
    readonly property string points: { const g = everybody.filter(t => t.inside); if (g.length) return g[g.length - 1].id; const away = everybody.filter(t => t.at && !t.me && world.home && Math.hypot(t.at[0] - world.home[0], t.at[1] - world.home[1]) > 200); return away.length === 1 ? away[0].id : "" }
    onPointsChanged: Qt.callLater(point); function point() { if (!mine && !typed) clear() }
    onEverybodyChanged: if (chosen && chosen !== "more" && !spotOf(chosen)) { chosen = ""; mine = false; point() }
    // A click on something chooses it, a second one opens it. On a column it asks what was heard there
    function press(id) { if (id === chosen) enter(); else choose(id) }
    function click(x, y) {
        const id = spots.hit(x, y), c = id ? null : ground.column(x, y); if (id) return press(id); if (!c) return clear()
        store.ask({ do: "about", level: c.level, at: c.at }, m => { if (m.error) return clear(); column = { id: m.id, name: m.says, says: m.road?.[m.road.length - 1]?.[0] ?? "", at: c.at, high: c.high }; chosen = m.id; mine = true })
    }
    function clear() { mine = false; column = null; chosen = typed || day ? "" : points }
    function near(at) { const p = ground.where(at[0], at[1], 0, Object.assign({ tilt: ground.lean(view.mpp) }, view)); return p.x > 60 && p.x < ground.width - 60 && p.y > 250 && p.y < ground.height - 140 }
    function choose(id, glides) { chosen = id; mine = id !== ""; const s = spotOf(id); if (s?.at && (glides || !near(s.at))) { const c = centre(s.at); go(c.x, c.y) } }
    function centre(at, mpp = view.mpp) { const s = { x: at[0], y: at[1], mpp, tilt: ground.lean(mpp) }, p = ground.under(ground.width * 0.5, ground.height * 0.6, s); return { x: 2 * at[0] - p.x, y: 2 * at[1] - p.y } }      // a little below the middle, as it stands on a stem
    function next(by) { const l = things.filter(t => !t.small && !t.me && spots.plan.at[t.id]).sort((a, b) => H.fold(a.name) < H.fold(b.name) ? -1 : 1).map(t => t.id); if (spots.plan.more) l.push("more"); if (l.length) choose(l[(l.indexOf(chosen) + (by < 0 && !l.includes(chosen) ? 0 : by) + l.length) % l.length], true) }
    // The next thing in this direction that is on the screen or not much further, else the ground moves by a third
    function arrow(dx, dy) {
        const W = ground.width, H_ = ground.height, plan = spots.plan, all = {}, from = plan.at[chosen] ?? (chosen === "more" ? plan.more : null) ?? plan.at["device/laptop"] ?? { x: W / 2, y: H_ / 2 }
        if (!found) { for (const id in plan.at) all[id] = plan.at[id]; if (plan.more) all.more = plan.more }
        for (const s of found ? found.spots : world.spots) if (s.at && !all[s.id]) { const p = plan.at[s.id] ?? ground.where(s.at[0], s.at[1], 0); all[s.id] = p } if (found) for (const id of fitting) if (plan.at[id]) all[id] = plan.at[id]
        let best = "", least = Infinity
        for (const id in all) { if (id === chosen) continue; const p = all[id], x = p.x - from.x, y = p.y - from.y, on = x * dx + y * dy, off = Math.abs(x * dy) + Math.abs(y * dx); if (on < 12 || off > on * 1.6 || p.x < -W * 0.5 || p.x > W * 1.5 || p.y < -H_ * 0.4 || p.y > H_ * 1.4) continue; const d = on + off * 2; if (d < least) { least = d; best = id } }
        if (best) choose(best); else go(view.x + dx * W / 3 * view.mpp, view.y + dy * H_ / 3 * view.mpp / Math.max(0.5, Math.cos(ground.tilt)))
    }
    function drag(x, y, x2, y2) { const a = ground.under(x, y), b = ground.under(x2, y2); jump(ground.px + a.x - b.x, ground.py + a.y - b.y, ground.mpp) }
    function closer(by, x, y, ms) {      // what is under the pointer, or is chosen, stays where it is
        const s = Object.assign({ tilt: ground.lean(view.mpp) }, view), p = spotOf(chosen)?.at, at = x === undefined ? p && near(p) ? { x: p[0], y: p[1] } : ground.under(ground.width / 2, ground.height * 0.55, s) : ground.under(x, y, s), was = ground.where(at.x, at.y, 0, s)
        const mpp = Math.max(0.8, Math.min(3400, view.mpp * 2 ** by)), t = { x: view.x, y: view.y, mpp, tilt: ground.lean(mpp) }; for (let i = 0; i < 4; i++) { const q = ground.under(was.x, was.y, t); t.x += at.x - q.x; t.y += at.y - q.y }
        go(t.x, t.y, mpp, ms)
    }

    // ---- what the keys do
    function key(k, mods, text, again) {
        const shift = mods & Qt.ShiftModifier, arrows = { [Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0], [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1] }
        if (mods & (Qt.MetaModifier | Qt.AltModifier)) return
        if (k === Qt.Key_Escape) { if (!again) back() }
        else if (mods & Qt.ControlModifier) { if (k === Qt.Key_Space && !again) tell() }
        else if (shift && k === Qt.Key_Up) day = ""
        else if (shift && (k === Qt.Key_Left || k === Qt.Key_Right)) step(k === Qt.Key_Left ? -1 : 1)
        else if (arrows[k]) arrow(...arrows[k])
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) next(shift ? -1 : 1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!again) enter() }
        else if (k === Qt.Key_Delete) { if (alone && !again) shell.send({ out: guest.inside }) }
        else if (k === Qt.Key_Backspace) typed = [...typed].slice(0, -1).join("")
        else if (k === Qt.Key_Home) { if (world.home) { clear(); const c = centre(world.home, 3.4); go(c.x, c.y, 3.4) } }
        else if (!typed && /^[+=]$/.test(text)) closer(-0.5)
        else if (!typed && /^[-_]$/.test(text)) closer(0.5)
        else if (text >= " " && text !== "\x7f" && (text.trim() || typed) && typed.length < 60) typed += text
    }
    readonly property bool bare: has && !world.spots.some(s => s.at && s.id !== "device/laptop"); readonly property bool empty: bare && !chosen       // nothing is connected yet, or nothing was heard
    // One thing back, then to the Flares
    function back() { if (typed) typed = ""; else if (day) day = ""; else if (mine && chosen) clear(); else leave() }
    function leave() { Niri.act("Field", { what: "back" }) }
    // What Enter opens: a sheet or a shell, and nothing for somebody unknown or where nothing fits
    readonly property string leads: { const t = spotOf(chosen); return chosen === "more" ? "world:devices" : t?.me ? "" : t ? t.to ?? (t.inside ? "" : "world:" + t.id) : empty ? "world:devices" : typed ? found && !fitting.length ? "" : "world:find/" + words : day ? "world:day/" + day : "" }
    function enter() {
        const at = leads; if (!at) return guest || typed && !chosen ? null : Niri.act("Field", { what: "closer" })
        // Beside the work in the Flare one came from, and the first time in the middle, as there one has to write. The shell says it if there is no such sheet
        clerk.ask(at.startsWith("ssh:") || empty ? { do: "open", at } : { do: "open", at, beside: true }, m => { if (m.error) line.ask("say " + H.flat(m.error).slice(0, 200)) }); leave()
    }
    // To Astrid goes what is chosen, in words: its name, its street and when, and never two numbers. The Line says so before it is sent
    function tell() {
        const t = spotOf(chosen), name = H.flat(t && !t.me ? t.name : title), send = l => { paper.setText(JSON.stringify({ words: "Tell me about " + name, name: "The exact place", text: "The exact place: " + l.filter(Boolean).join("\n") })); line.ask("about " + paper.path) }
        if (t && !t.me && !/^(machine|guest)\//.test(t.id)) store.ask({ do: "about", id: t.id }, m => send([name, t.note, m.says, ...(m.rows ?? []).slice(0, 20).map(r => [r.text, r.note, r.end].filter(Boolean).join(", "))])); else send([name, t?.note, says])
    }
    FileView { id: paper; path: v.folder + "/about-world.json"; preload: false; blockWrites: true; printErrors: false }
    Scope { id: line; function ask(words) { said.text = words; said.connected = false; said.connected = true } Socket { id: said; property string text; path: v.folder + "/line.sock"; onConnectedChanged: if (connected) { write(text + "\n"); flush() } parser: SplitParser { onRead: said.connected = false } } }

    // `line world ADDRESS`: a device, a place, a day, words
    function show(address) {
        const [, kind, rest] = /^(?:world:)?(\w*)\/?(.*)$/.exec(address) ?? []
        if (!has) return Qt.callLater(() => wanted = address)
        typed = ""; if (kind === "day") { day = rest; return } day = ""
        if (kind === "find") typed = rest; else if (rest) store.ask({ do: "find", words: rest }, m => { const id = kind + "/" + rest; if (!spotOf(id)) column = (m.spots ?? []).find(s => s.id === id) ?? null; choose(id, true) })
    }
    property string wanted: ""; onHasChanged: if (wanted) { show(wanted); wanted = "" }

    // ---- the words above
    readonly property bool away: { const h = world.home ?? [0, 0]; return ground.width > 0 && Math.hypot(view.x - h[0], view.y - h[1]) > ground.width * 0.6 * view.mpp }
    readonly property string title: {
        if (typed) return typed
        const l = away ? names.map(([n, x, y]) => [Math.hypot(x - view.x, y - view.y), n]).sort((a, b) => a[0] - b[0])[0] : null
        return H.flat(l ? l[1] : away ? "" : world.place) || "The world"
    }
    readonly property string first: silent || (typed && !empty ? found ? !found.spots.length && fitting.length ? fitting.length + (fitting.length > 1 ? " machines fit" : " machine fits") + ` '${words}'` : found.says : "" : day ? told : H.flat(world.says))
    readonly property string second: H.flat(who.inside)
    readonly property string says: [first, second].filter(Boolean).join(". ")

    // Where the ways of the chosen day end: whose they are, and when. Those that end together stand together
    readonly property var ends: {
        const l = []; if (day) for (const w of ways) { const p = w.line[w.line.length - 1], name = H.flat(everybody.find(t => t.id === "device/" + w.machine)?.name ?? w.machine), e = l.find(e => Math.hypot(e.x - p[0], e.y - p[1]) < 100); if (!e) l.push({ x: p[0], y: p[1], t: p[2], names: [name] }); else { e.t = Math.max(e.t, p[2]); if (!e.names.includes(name)) e.names.push(name) } }
        return l.map(e => [e.names.join(" and ") + ", " + Qt.formatTime(new Date(e.t * 1000), "h:mm AP"), e.x, e.y])
    }

    // The first word of each is a key, as below a sheet
    readonly property var foot: empty ? ["Enter connects your devices"] : [alone ? "Delete puts " + (guest.name === "Somebody" ? "them" : H.brief(guest.name, 24)) + " out" : guest ? "Hold Esc to put everybody out" : away && world.home ? "Home leads home" : "Arrows choose", leads.startsWith("ssh:") ? "Enter opens its shell" : leads ? "Enter opens it beside your work" : "", "Tab next device", "Letters find", day ? "Shift+Up all days" : "Shift+Left a day before"].filter(Boolean)

    PanelWindow {
        id: win
        property real there: v.open ? 1 : 0; Behavior on there { enabled: v.warm; NumberAnimation { duration: 260; easing.type: Easing.OutQuad } }
        property real come: visible ? 1 : 0; Behavior on come { NumberAnimation { duration: 120 } }
        screen: Quickshell.screens.find(s => s.name === v.on) ?? null; visible: v.on !== "" && (v.has || v.silent !== "") && there > 0; color: Qt.alpha(Tokens.ground, there * come); exclusionMode: ExclusionMode.Ignore
        anchors { top: true; bottom: true; left: true; right: true }
        WlrLayershell.namespace: "astrid-world"; WlrLayershell.layer: WlrLayer.Top
        mask: Region { item: v.open ? all : null }
        Item {
            id: all
            anchors.fill: parent; opacity: win.there * win.come
            Connections { target: all.Window.window; function onFrameSwapped() { if (v.open && !v.drawn) { v.drawn = true; shell.send({ there: 1 }) } } }
            MouseArea {
                anchors.fill: parent; property point was; property bool moved
                onPressed: e => { was = Qt.point(e.x, e.y); moved = false }
                onPositionChanged: e => { if (!moved && Math.hypot(e.x - was.x, e.y - was.y) < 6) return; moved = true; v.drag(was.x, was.y, e.x, e.y); was = Qt.point(e.x, e.y) }
                onClicked: e => { if (!moved) v.click(e.x, e.y) }
                // Two fingers tell pixels and move the ground, a wheel tells notches and goes closer or further
                onWheel: e => { const p = e.pixelDelta; if (e.phase !== Qt.NoScrollPhase) v.drag(e.x, e.y, e.x + p.x, e.y + p.y); else v.closer(-e.angleDelta.y / 240, e.x, e.y, 120) }
            }
            PinchHandler { target: null; onScaleChanged: by => { if (active) v.closer(-Math.log2(by), centroid.position.x, centroid.position.y, 0) } }
            // As wide as the screen from the start, so that the ground can be asked for before the surface is there
            Ground { id: ground; width: win.screen?.width ?? 0; height: win.screen?.height ?? 0; lines: v.lines; tint: v.day ? Tokens.ink : "#34343f"; least: v.day ? 0.9 : 0.6; onWidthChanged: if (v.has && width) { v.placed = false; v.came() } }
            Spots { id: spots; anchors.fill: ground; ground: ground; things: v.things; towns: (v.have?.level > 1 ? v.names : []).concat(v.ends); chosen: v.chosen; lives: v.settled; onPressed: id => v.press(id) }
            component Words: Text { color: Tokens.soft; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; font { family: Tokens.face; pixelSize: 15 } Accessible.role: Accessible.StaticText; Accessible.name: text }
            Words { x: 48; y: 40; width: Math.min(implicitWidth, all.width - 96); text: v.title; color: Tokens.ink; font { pixelSize: 46; letterSpacing: -0.9 } }
            // Who is in here can always be read to its end; where the things are gives way
            Words { id: half; x: 50; y: 100; width: Math.min(implicitWidth, all.width - 100 - rest.implicitWidth); text: v.first }
            Words { id: rest; x: 50 + half.width; y: 100; text: (v.first && v.second ? ". " : "") + v.second; Accessible.name: v.second }
            Days { id: days; visible: !v.bare; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 84 } hours: v.world.hours; day: v.day; now: { v.today; return new Date() } onPressed: d => v.day = v.day === d ? "" : d }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter; y: parent.height - 78; spacing: 22
                Repeater { model: v.foot; Row { id: one; required property string modelData; readonly property int cut: (modelData + " ").indexOf(" "); Words { text: one.modelData.slice(0, one.cut) + " "; font.pixelSize: 13 } Words { text: one.modelData.slice(one.cut + 1); color: Tokens.faint; font.pixelSize: 13 } } }
            }
        }
    }
}
