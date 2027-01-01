//@ pragma ShellId astrid-pieces
//@ pragma AppId astrid-piece
// Qt asks for the keyboard for every window it opens, and the engine then puts a new card over your work. Whoever wants a card in the middle calls it
//@ pragma Env QT_WAYLAND_DISABLED_INTERFACES = xdg_activation_v1
// The letters of the dialog that chooses a file or a folder
//@ pragma Env QT_QUICK_CONTROLS_STYLE = Basic
//@ pragma Env QT_QUICK_CONTROLS_CONF = /usr/share/astrid/shell/parts/dialog.conf
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.UPower
import "language.js" as L
import "tables.js" as Tables

// The view: one process that draws all cards. It asks the keeper for everything and does nothing itself.
ShellRoot {
    id: v
    property var cards: ({}); property var read: ({}); property real now: Date.now() / 1000
    readonly property var here: Niri.at      // asked for from the start, or the first card would not know whether there is work beside it
    readonly property string folder: Quickshell.env("XDG_RUNTIME_DIR")
    readonly property int slow: UPower.onBattery ? 15 : 5; readonly property bool locked: lock.text().trim() !== ""
    FileView { id: lock; path: v.folder + "/astrid-locked"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }

    // A window for each number: a card can change its name, its window stays
    property var ids: []; property int last: 0
    Variants { id: windows; model: v.ids; Piece { required property int modelData; view: v; onClosed: v.shut(name) } }
    readonly property Timer touched: Timer { interval: 1100 }
    function card(name, middle) {
        if (cards[name]) return cards[name]
        ids = ids.concat(++last); const c = windows.instances.find(x => x.modelData === last); c.name = name; c.called = !!middle; quit.stop(); return cards[name] = c
    }
    function drop(name) {
        const c = cards[name]; if (!c) return; delete cards[name]; c.piece = null; ids = ids.filter(i => i !== c.modelData)
        for (const k in read) if (!Object.values(cards).some(c => c.keys[k])) delete read[k]
        if (!ids.length) quit.restart()
    }
    function shut(name) { if (!cards[name]) return; cards[name].commit(); send({ do: "seen", name, how: "away" }); drop(name) }

    function send(m) { if (keeper.connected) { keeper.write(JSON.stringify(m) + "\n"); keeper.flush() } return keeper.connected }
    function got(line) {
        let m; try { m = JSON.parse(line) } catch (e) { return }
        const [what] = Object.keys(m), d = m[what]
        if (what === "show") { card(d.name, d.middle).show(d.text, d.values); drawn(d.name) }
        else if (what === "draw") { card(d.name, !here || !here.things.length).draw(d.kind, d.text, d.open, d.cut); drawn(d.name) }
        else if (what === "read") { read[d.key] = d; for (const n in cards) if (cards[n].keys[d.key] && cards[n].how !== "away") cards[n].refresh() }
        else if (what === "did") cards[d.name]?.say(d.at, d.words, d.how === "undone")
        else if (what === "pressed") cards[d.name]?.act("root", null, d.does)
        else if (what === "renamed") { const c = cards[d.name]; if (c) { delete cards[d.name]; cards[d.to] = c; c.name = d.to } }
        else if (what === "hide") drop(d)
        else if (what === "box") cards[d.name]?.stands(d.is, d.wrong)
        else if (what === "back") { if (cards[d]) send({ do: "gives", name: d, back: { rows: cards[d].behind(), text: cards[d].text } }) }
        else if (what === "edit") cards[d]?.edit()
        else if (what === "check") send({ do: "checked", id: d.id, faults: L.read(d.text, Tables.T, false).faults })
        else if (what === "there") soon({ do: "here", n: d })
    }
    // Time that shows: a running timer each second, a reading that grows old, how long until June
    function pace() { let s = 0; for (const n in cards) { const c = cards[n]; if (c.beat && c.how !== "away" && (!s || c.beat < s)) s = c.beat } const ms = s === 1 ? 1005 - Date.now() % 1000 : s * 1000; if (!s) tick.stop(); else if (!tick.running || tick.interval > ms) { tick.interval = ms; tick.restart() } }
    Timer { id: tick; onTriggered: { for (const n in v.cards) if (v.cards[n].beat && v.cards[n].how !== "away") v.cards[n].refresh(); v.pace() } }
    // Midnight: "today" begins anew, also in a card that reads nothing. The clock says it up to a second too early
    SystemClock { precision: SystemClock.Hours; onDateChanged: anew.restart() }
    Timer { id: anew; interval: 2000; onTriggered: { for (const n in v.cards) v.cards[n].refresh() } }
    // Said only when it has been drawn: all of it is one thread, and a frame comes before this timer
    property var tells: []
    function soon(m) { tells.push(m); if (!told.running) told.start() }
    Timer { id: told; interval: 40; onTriggered: { const all = v.tells; v.tells = []; for (const m of all) v.send(m) } }
    function drawn(name) { soon({ do: "drawn", name }) }
    Socket {
        id: keeper
        path: v.folder + "/astrid/pieces.sock"; connected: true; parser: SplitParser { onRead: m => v.got(m) }
        onConnectedChanged: if (connected) { v.send({ do: "draws" }); for (const n in v.cards) { const c = v.cards[n]; c.sent = c.given = ""; c.commit(); c.refresh() } } else back.start()
    }
    Timer { id: back; interval: 500; onTriggered: keeper.connected = true }
    Timer { id: quit; interval: 60000; running: true; onTriggered: Qt.quit() }
}
