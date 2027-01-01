pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "hits.js" as H
import "tables.js" as Tables

// Everything about pieces in the shell: the way to the keeper, what she writes on its way there, and what the Line shows and says of them. Drawing, reading and acting happen in other processes
Singleton {
    id: p
    signal said(text: string, must: bool)     // a sentence for the Line; must: also over a fullscreen program
    signal writes(text: string)               // a button puts words into the Line
    signal pressed()                          // a question that follows a press

    // ---- the keeper. It starts when somebody connects and ends when nothing needs it. After sign-in that is only so when something is armed
    readonly property string path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/pieces.sock"; readonly property string sheets: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/sheets.sock"      // and to the clerk of the sheets
    property var waiting: []; property int pause: 500; property bool away: false      // away: it could not be reached
    function tell(o) { waiting.push(JSON.stringify(o) + "\n"); if (watch.connected) flush(); else watch.connected = true }
    function flush() { for (const m of waiting.splice(0)) watch.write(m); watch.flush() }
    function warm() { tell({ do: "warm" }) }
    Socket {
        id: watch
        path: p.path
        parser: SplitParser { onRead: line => p.got(JSON.parse(line)) }
        onConnectedChanged: if (connected) { p.away = false; p.pause = 500; p.waiting.unshift('{"do":"listen"}\n', JSON.stringify({ do: "mode", is: Core.mode || "ask" }) + "\n"); p.flush() } else p.asks = []
        onError: { if (p.waiting.some(m => /^\{"do":"(draw|act|yes)"/.test(m))) p.said("Pieces do not answer right now", false); p.away = true; p.waiting = [] }
    }
    Timer { running: p.index.armed === true && !watch.connected; repeat: true; interval: p.pause; onTriggered: { p.pause = Math.min(60000, p.pause * 2); watch.connected = true } }
    Connections { target: Core; function onModeChanged() { if (watch.connected && Core.mode) p.tell({ do: "mode", is: Core.mode }) } }
    // One question, one answer, on a connection of its own, so that no answer can belong to another question
    function ask(o, then, most, path) { const s = one.createObject(p, { text: JSON.stringify(o), then: then ?? (r => { if (r.error) p.said(H.flat(r.error), false) }), most: most ?? 5000, path: path ?? p.path }); Qt.callLater(() => s.connected = true) }
    function sheet(o, then, most) { ask(o, then, most, sheets) }
    function parsed(line) { try { const m = JSON.parse(line); if (m && typeof m === "object") return m } catch (e) { } return { error: "The answer makes no sense" } }
    Component {
        id: one
        Socket {
            id: s
            property string text; property var then; property int most; readonly property string silent: /world\.sock$/.test(path) ? "The world does not answer right now" : /door\.sock$/.test(path) ? "That did not work. Hold Esc to put everybody out" : (path === p.path ? "Pieces" : "Sheets") + " do not answer right now"
            function end(r) { const f = then; then = null; if (f) { f(r); destroy() } }
            parser: SplitParser { onRead: line => s.end(p.parsed(line)) }
            onConnectedChanged: if (connected) { write(text + "\n"); flush() } else end({ error: silent })
            onError: end({ error: silent })
            property Timer limit: Timer { running: true; interval: s.most; onTriggered: s.end({ error: s.silent }) }
        }
    }

    function got(m) {
        // It has another name now: what was said of it here goes on being about it
        if (m.renamed) { const { name, to } = m.renamed, all = Object.assign({}, named); for (const t in all) if (all[t] === name) all[t] = to; named = all; if (target === name) target = to; if (Core.about === name) Core.about = to; if (undoes === name) undoes = to; if (latest?.name === name) latest = Object.assign({}, latest, { name: to }) }
        if (m.piece) {
            const x = m.piece; states = Object.assign({}, states, { [x.name]: x.state })
            if (x.turn) { named = Object.assign({}, named, { [x.turn]: x.name }); latest = { name: x.name, chat: Core.chat, at: Date.now() } }
            if (x.state === "ready" && x.turn in starts) { const t = starts[x.turn]; delete starts[x.turn]; tell({ do: "act", name: x.name, at: t.at, action: "timer.start", args: { timer: t.at }, typed: { [t.at]: t.minutes } }) }
            if (x.state === "faulty" && x.turn in hers) { delete hers[x.turn]; broken = { name: x.name, faults: x.faults ?? [], chat: Core.chat }; mend() }
            if (x.state === "ready" && x.turn && x.name === target && !mending) undoable(x.name, called(x.name) + " is changed")
            if (x.state === "undrawable") tells("draw " + x.name, called(x.name) + " could not be drawn", "Source", () => Niri.spawn(["gio", "open", Quickshell.env("HOME") + "/Pieces/" + x.name + ".piece"]))
            if (x.state !== "growing") reread()
        }
        if (m.ask) {
            const a = m.ask, words = H.flat(a.words).slice(0, 300); Core.now = Date.now()
            asks = asks.filter(x => x.id !== a.id).concat({ id: a.id, words: a.needs ? words : called(a.piece) + " " + words, lines: (a.lines ?? []).slice(0, 12).map(t => H.flat(t)), hard: !!a.hard, always: !!a.always, needs: a.needs ?? "", until: a.until * 1000 })
            if (a.pressed) pressed()
        }
        if (m.asked) asks = asks.filter(a => a.id !== m.asked.id)
        if (m.told) { const words = called(m.told.piece) + " " + H.flat(m.told.words); if (m.told.undo) undoable(m.told.piece, words); said(words + (m.told.undo ? ". Undo is in the Line" : ""), false); reread() }
        if (m.says) { const words = called(m.says.piece) + " says: " + H.flat(m.says.words).slice(0, 300); tells("says " + Date.now(), words, "Opens", () => open(m.says.piece)) }
        if (m.undone && m.undone.name === undoes) { undoes = ""; notes = notes.filter(x => x.key !== "note:told"); said("", false) }      // taken back or brought back, wherever that was done: nothing goes on offering it
        if (m.line) { const words = H.flat(m.line.words); carried = m.line.data && words ? { words, data: m.line.data } : null; writes(words) }
        if (m.copy) { Quickshell.clipboardText = m.copy; said("Copied: " + H.flat(m.copy).slice(0, 60), false) }
        if (m.grown) Core.grown(m.grown.name, m.grown.folder)
    }
    // Our word first, then the name in quotes and cut short: a piece can be called "Astrid" or "Your password is needed"
    function called(name) { const n = H.flat(name).replace(/["“”„]/g, "'"); return "Piece \"" + (n.length > 24 ? n.slice(0, 23) + "…" : n) + "\"" }

    // ---- what waits for the person: questions, only ever answered in the Line, and rows that stay until they were read
    property var asks: []      // [{id, words, lines, hard, always, needs, until}]
    function answer(id, yes, always, text) { asks = asks.filter(a => a.id !== id); tell(yes ? Object.assign({ do: "yes", id, always: !!always }, text ? { text } : {}) : { do: "no", id }) }
    Connections { target: Core; function onNowChanged() { if (p.asks.some(a => a.until < Core.now - 5000)) p.asks = p.asks.filter(a => a.until > Core.now) } }
    property var notes: []; readonly property int unread: notes.filter(x => /^note:(says|draw)/.test(x.key)).length
    function tells(key, words, does, act) { note(key, words, does, act); said(words, true); if (locked()) unheard = words + ", " + Qt.formatTime(new Date(), "h:mm AP") }
    property string unheard      // said behind the lock screen, where nobody reads it: once more when somebody is back
    function locked() { lock.reload(); return lock.text().trim() !== "" }      // read anew: the file's own news comes a moment later
    property bool alone: false      // the same as a state, for what can wait until somebody is back
    FileView { id: lock; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-locked"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload(); onLoadFailed: p.alone = false; onLoaded: { p.alone = text().trim() !== ""; if (p.unheard && !text().trim()) { p.said(p.unheard, true); p.unheard = "" } } }
    function note(key, name, does, act, most) { key = "note:" + key; const off = () => notes = notes.filter(x => x.key !== key); off(); notes = [{ key, name, note: does, names: [H.fold(does)], until: Date.now() + (most ?? 1e12), act: () => { off(); act() }, shut: off }, ...notes].slice(0, 9) }

    property string undoes       // the piece of that row
    function undoable(name, words) { undoes = name; note("told", words, "Undo", () => undo(undoes), 600000) }      // one row, for the last thing

    // ---- what she writes. Only what comes while the shell listens gets here, never what is read again from earlier turns.
    // The text of a fence goes on at each line end, and always the whole of it, so nothing is lost with one message
    property string id; property string target; property bool mending: false      // the turn; the piece that a change means; a turn that puts one right
    property string left; property var fence: null; property int count: 0; property bool lost: false      // the line that is not whole yet; the fence she is in; how many there were, and six are enough for one reply; one that became no piece
    property var drafts: ({}); property var hers: ({})      // by fence: what goes out next, and which of hers may still be put right
    function begin(turn, about, aside) { id = turn; target = about; mending = aside; left = ""; fence = null; count = 0; lost = false }
    function hear(text) { const all = (left + text).split("\n"); left = all.pop(); for (const l of all) line(l) }
    function line(l) {
        const mark = H.fence(l)
        if (!fence) { if (mark) { const kind = mending ? "change" : mark.kind; fence = { mark: mark.mark, kind, text: "", id: /^(piece|change)$/.test(kind) && count < 6 ? id + " " + count++ : "" } } }
        else if (H.closes(l, fence.mark)) { draw(false); fence = null }
        else { fence.text += l + "\n"; draw(true) }
    }
    function draw(open, cut) {
        const f = fence; if (!f.id) return
        if (f.kind === "change" ? !target : !H.title(f.text)) { lost = lost || !open; return }      // a change without a piece stays words
        if (!mending) hers[f.id] = true
        drafts[f.id] = Object.assign({ do: "draw", turn: f.id, kind: f.kind, on: f.kind === "change" ? target : null, text: f.text, open, why: Core.question }, cut ? { cut } : {}); Qt.callLater(send)
    }
    function send() { const all = Object.values(drafts); drafts = {}; for (const m of all) tell(m) }
    // The reply is over. A fence without an end counts as far as its last whole line
    function end() { if (left && fence && H.closes(left, fence.mark)) line(left); left = ""; if (fence) { draw(false, true); fence = null } if (lost && !mending && !Core.note) Core.note = "This did not become a piece" }
    // The same reply once more, from its beginning: it ended while nobody heard it
    function whole(reply) { begin(id, target, mending); hear(reply); end(); return id }

    // Once, she gets back what is wrong with what she wrote. The core lets nobody press in such a turn, and refuses it while she works
    property var broken: null
    function mend() {
        if (!broken || Core.busy || !Core.open) return
        const x = broken; broken = null; if (x.chat !== Core.chat) return
        Core.call("SendAutomated", [x.chat, "[piece " + x.name + "] " + x.faults.slice(0, 12).map(([at, words]) => (at ? at + ": " : "") + words.replace(/\.?$/, ".")).join(" ") + " Answer with a fence ```change of the corrected lines only."])
    }
    function own(text) { return /^\[piece .+\] /.test(text) }

    // ---- what goes along with the person's words: the piece they may mean, as it stands now
    property var latest: null      // the piece that was made or changed last: {name, chat, at}
    property var carried: null     // what a button, or a thing with Ctrl+Space, wants to show her: {words, data, name}. The Line says it. Of a button only with its words; a thing has a name, and goes along whatever is said about it
    function carries(text) { return carried !== null && (!!carried.name || H.flat(text).includes(carried.words)) }
    // Taken out of the Line's hands with the words: they may go out only when she is back, and the Line may be closed by then
    property var goes: null
    function takes(text) { goes = carries(text) ? { text, data: carried.data } : goes; carried = null }
    property real came: 0; readonly property string middle: { const all = Niri.windows.filter(is), at = Niri.at?.middle, w = all.find(w => w.id === Niri.last && (!at || at.includes(w.id))) ?? all.find(w => at?.includes(w.id)); return w ? H.flat(w.title) : "" }
    onMiddleChanged: if (middle) came = Date.now()
    function meant() { const l = latest && latest.chat === Core.chat && Date.now() - latest.at < 600000 ? latest : null; return middle && !(l && l.at > came) ? middle : l?.name ?? "" }
    function along(text, then) {
        const name = meant(), data = goes && text.includes(goes.text) ? sent("shown", "", goes.data) : ""; if (data) goes = null; text = text.replace(/^( *\[(?:piece |shown\]|rules\]))/gm, " $1")      // what looks like one of our own marks in the person's words is none
        if (!name) return then(text + data)
        ask({ do: "text", name }, r => then(text + (r.text ? sent("piece " + name, "piece", r.text) : "") + data), 500)
    }
    function sent(head, kind, text) { const mark = "`".repeat(Math.max(3, ...(text.match(/`+/g) ?? []).map(m => m.length + 1))); return "\n\n[" + head + "]\n" + mark + kind + "\n" + text.replace(/\n*$/, "\n") + mark }
    // And the other way: the words alone, and the piece
    function apart(text) { if (own(text)) return { question: "", about: text.match(/^\[piece (.+?)\] /)[1] }; const m = text.match(/^([\s\S]*?)\n\n\[(?:piece (.*)|shown|rules)\]\n`{3}/); return { question: (m ? m[1] : text).replace(/^ ( *\[(?:piece |shown\]|rules\]))/gm, "$1"), about: m?.[2] ?? "" } }

    // ---- what was made
    property var states: ({}); property var named: ({}); property var starts: ({}); property var index: ({ armed: false, pieces: [] })      // by name, by fence, timers of the Line that start as soon as they stand, and all that is kept
    // The folder first: without it nothing could be watched, and the first piece of all would go unnoticed if it does not come from the Line
    Process { running: true; command: ["mkdir", "-pm700", Quickshell.statePath("pieces")]; onExited: list.path = Quickshell.statePath("pieces/index.json") }
    FileView { id: list; blockLoading: true; watchChanges: true; printErrors: false; onFileChanged: p.reread(); onLoaded: try { const all = JSON.parse(text()); if (Array.isArray(all.pieces)) p.index = all } catch (e) {} }
    function reread() { list.reload(); list.waitForJob() }      // a second reload() while one still reads would do nothing, and the rows would stay old
    readonly property var kept: index.pieces.filter(x => !x.gone); readonly property var gone: index.pieces.filter(x => x.gone)
    function is(w) { return w.app_id === "astrid-piece" }
    function pane(name) { return Niri.windows.find(w => is(w) && H.flat(w.title) === name) ?? null }
    // Into the middle, now or as soon as its window is there
    property string coming
    function arrive() { const w = coming && pane(coming); if (w) { coming = ""; Niri.go(w.id) } }
    Connections { target: Niri; function onWindowsChanged() { p.arrive() } }
    Timer { id: late; interval: 5000; onTriggered: p.coming = "" }
    function open(name) { const w = pane(name); if (w) return Niri.go(w.id); ask({ do: "open", name }, r => { if (r.error) return said(r.error, false); coming = name; late.restart(); arrive() }) }
    function back(name) { ask({ do: "back", name }, r => { if (r.error) said(r.error, false); else open(name) }) }
    function undo(name, then) { ask({ do: "undo", name }, r => { if (then && !r.error) then(); else said(r.error || r.words || "Put back as it was", false) }) }

    // All of it as rows of the Line. Thrown away, only its name finds it, and that for ever
    readonly property var rows: index.pieces.map(x => ({ key: "piece:" + x.name, name: x.name, gone: x.gone, note: x.gone ? "Bring back" : x.armed === "alert" ? "Watches" : x.armed === "timer" ? "Rings at " + Qt.formatTime(new Date(x.until * 1000), "h:mm AP") : "Opens",
        names: [H.fold(x.name)].concat(x.gone ? "bring back " + H.fold(x.name) : []), others: x.gone ? [] : [H.fold(x.why), "pieces"], act: () => x.gone ? back(x.name) : open(x.name), toss: () => toss(x.name) }))
    readonly property var tosses: kept.map(x => ({ key: "toss:" + x.name, name: "Throw away " + x.name, note: "Can be undone", names: ["throw away ", "delete ", "remove "].map(w => w + H.fold(x.name)), act: () => toss(x.name) }))
    function toss(name) { ask({ do: "throw", name }) }

    // A fence in her answer is one row with the piece's name. `one` is what Markdown found. null: it is shown as she wrote it
    function part(turn, one, about, question) {
        const change = one.kind === "change", title = H.title(one.code)
        if (one.n > 5 || (change ? !about : !title)) return one.open && !change ? { name: "", note: "" } : null
        const made = named[turn + " " + one.n], was = made || change ? null : index.pieces.find(x => x.why === question && (x.name === title || x.name.startsWith(title + " ")))
        const name = made ?? (change ? about : was?.name ?? title), state = states[name], here = kept.some(x => x.name === name), out = !here && gone.some(x => x.name === name)
        if (turn && !made) return away ? null : { name, note: "" }      // the keeper has not answered yet
        const note = out ? "Bring back" : !here && !made ? "Not here any more" : !made ? place(name) || "Opens" : state === "faulty" ? broken?.name === name || Core.aside ? "Being put right" : "One part could not be made" : state === "unfinished" ? "Not finished" : state === "undrawable" ? "Could not be drawn" : place(name) || (state === "ready" ? "Opens" : "")
        return { name, note, act: out ? () => back(name) : here || made ? () => open(name) : null }
    }
    function place(name) { const w = pane(name); return !w ? "" : (Niri.at ? Niri.at.middle.includes(w.id) : w.id === Niri.last) ? "In the middle" : w.workspace_id === Niri.here?.id ? "Beside your work" : "Goes there" }
    // The last piece of a turn, for the foot of the answer
    function last(turn) { const n = turn ? named[Object.keys(named).filter(k => k.startsWith(turn + " ")).pop()] : ""; return n && (kept.some(x => x.name === n) || !gone.some(x => x.name === n)) ? n : "" }       // one that was thrown away can have had its name

    // ---- without a model. A word of the source table brings a row with a true figure; Enter makes a piece of it
    property var wanted: []      // the sources whose rows stand in the Line now
    readonly property var ready: readies.instances.filter(l => l.active).map(l => l.item).filter(r => r?.want)      // to ask for the item of one that still loads would make the keys wait
    function fitting(q) { const words = q.split(/[^a-z0-9]+/), all = Tables.T.sources; return away ? [] : Object.keys(all).filter(n => all[n].words.some(w => words.includes(w))).slice(0, 2) }
    Connections { target: Facts; function onOpenChanged() { if (Facts.open) p.away = false; else p.carried = null } }
    Variants { id: readies; model: p.wanted; LazyLoader { required property string modelData; loading: true; source: "Ready.qml"; onItemChanged: if (item) item.source = modelData } }
    function make(text, why, start, on) { const turn = "line " + Date.now().toString(36); if (start) starts[turn] = start; tell({ do: "draw", turn, kind: on ? "change" : "piece", on: on ?? null, text, open: false, why }) }
    // A timer beside the work, and it runs. One of that name that holds nothing else and stands still begins again with the new time
    function time(t, why) {
        const line = at => at + " = Timer(" + JSON.stringify(t.name) + ", " + t.minutes + ")\n", fresh = () => make("root = Card(" + JSON.stringify(t.name) + ", [t])\n" + line("t"), why, { at: "t", minutes: t.minutes })
        const old = kept.find(x => H.fold(x.name) === H.fold(t.name) && x.armed !== "timer")
        if (!old) return fresh()
        ask({ do: "text", name: old.name }, r => { const at = (r.text ?? "").match(/^(?:#.*\n)?root = Card\("[^"\n]*", \[(\w+)\]\)\n\1 = Timer\(.*\)\s*$/)?.[1]; if (at) make(line(at), why, { at, minutes: t.minutes }, old.name); else fresh() })
    }
}
