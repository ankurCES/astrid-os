//@ pragma ShellId astrid-sheets
//@ pragma AppId astrid-sheet
// As in view.qml: a new sheet comes into the middle when somebody opens it, not because Qt asks for the keyboard
//@ pragma Env QT_WAYLAND_DISABLED_INTERFACES = xdg_activation_v1
import QtQuick
import Quickshell
import Quickshell.Io

// The window process of all sheets. It draws, says which keys were pressed, and keeps what was typed until the clerk has it on the disk
ShellRoot {
    id: v
    property var sheets: ({}); property int hand: -1        // hand: the number of the one that had the keyboard last
    readonly property var here: Niri.at      // asked for from the start, or the first sheet would not know where it stands
    readonly property string folder: Quickshell.env("XDG_RUNTIME_DIR"); readonly property bool locked: lock.text().trim() !== ""
    FileView { id: lock; path: v.folder + "/astrid-locked"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }

    // A window for each number: a sheet goes from address to address, its window stays
    property var ids: []; property int last: 0
    Variants { id: windows; model: v.ids; Sheet { required property int modelData; view: v; number: modelData; onClosed: v.shut(at) } }
    function open(at, middle) {
        if (sheets[at]) return middle && sheets[at].come()
        ids = ids.concat(++last); const w = windows.instances.find(x => x.modelData === last); w.at = at; w.called = !!middle; w.back = middle === null; w.own = middle !== false; quit.stop(); sheets[at] = w
    }
    function drop(at) { const w = sheets[at]; if (!w) return; delete sheets[at]; ids = ids.filter(i => i !== w.modelData); if (!ids.length) quit.restart() }
    function shut(at) { if (!sheets[at]) return; sheets[at].commit(true); send({ do: "shut", at }); drop(at) }

    // What was typed. One text of a field is under way at a time; what the clerk has not written yet is sent again, also to a new one and when the sheet is closed
    property var pens: ({}); property int count: 0
    function busy(at, field) { return pens[at + "\n" + field]?.next !== undefined }
    function write(at, field, text, save, known, base) { const k = at + "\n" + field, p = pens[k] ?? (pens[k] = { at, field, known, base }); p.next = text; p.save = p.save || save; pump(p) }
    function pump(p) {
        if (p.next === undefined || p.under !== undefined || !clerk.connected) return
        p.under = p.next; p.saves = p.save; p.save = false; out(p)
    }
    function out(p) {
        p.n = ++count
        send(Object.assign({ do: "write", at: p.at, field: p.field, n: p.n, text: p.under, hash: p.known }, p.saves ? { save: true } : {}, p.told ? {} : { base: p.base })); p.told = true
    }
    function saved(d) {
        const k = d.at + "\n" + d.field, p = pens[k]; if (!p || p.n !== d.n) return
        p.known = d.hash; p.base = p.under; const more = p.next !== p.under || p.save; p.under = undefined; p.told = !!sheets[d.at]; sheets[d.at]?.wrote(d.field, p.known, p.base)      // a text without a sheet is forgotten over there
        if (more) return pump(p)
        delete pens[k]; if (!ids.length && !clerk.connected) Qt.quit()
    }

    // A key that comes while the clerk starts anew waits for it
    property var later: []
    function send(m) { if (clerk.connected) { clerk.write(JSON.stringify(m) + "\n"); clerk.flush() } else if (/^(word|go|look|ask)$/.test(m.do)) later.push(m) }
    function got(line) {
        let m; try { m = JSON.parse(line) } catch (e) { return }
        const [what] = Object.keys(m), d = m[what]
        if (what === "sheet") sheets[d.at]?.show(d)
        else if (what === "open") open(d.at, d.middle)
        else if (what === "said") sheets[d.at]?.hear(d)
        else if (what === "saved") saved(d)
        else if (what === "moved") {
            if (d.same) for (const [k, p] of Object.entries(pens)) if (p.at === d.at) { delete pens[k]; p.at = d.to; pens[d.to + "\n" + p.field] = p }
            const w = sheets[d.at]; if (w) { delete sheets[d.at]; sheets[d.to] = w; d.same ? w.renamed(d.to) : w.go(d.to) }
        }
        else if (what === "close") drop(d)
        else console.warn(line.slice(0, 300))
    }
    // The clerk can end: its socket starts it anew, and everything here goes on from where it was
    property string lost
    Timer { id: gone; interval: 300; onTriggered: { v.lost = interval === 300 ? "Starting again" : "The helper does not start. See: journalctl --user -u astrid-sheets"; if (interval === 300) { interval = 4700; restart() } else v.later = [] } }
    Socket {
        id: clerk
        path: v.folder + "/astrid/sheets.sock"; connected: true; parser: SplitParser { onRead: m => v.got(m) }
        onConnectedChanged: {
            if (!connected) { for (const at in v.sheets) v.sheets[at].forget(); if (!v.ids.length && !Object.keys(v.pens).length) return Qt.quit(); if (!gone.running && !v.lost) { gone.interval = 300; gone.start() } return back.start() }
            v.send({ do: "view" }); for (const at in v.sheets) { v.send({ do: "there", at }); v.sheets[at].tell() }
            for (const k in v.pens) { const p = v.pens[k]; p.told = false; if (p.under === undefined) v.pump(p); else v.out(p) }      // what is under way goes once more as it was: it may be there already, and only the answer was lost
            v.later.splice(0).forEach(v.send)
            quit.running = !v.ids.length
        }
    }
    function heard() { gone.stop(); lost = "" }
    Timer { id: back; interval: 250; onTriggered: clerk.connected = true }
    Timer { id: quit; interval: 60000; onTriggered: if (!Object.keys(v.pens).length) Qt.quit() }
}
