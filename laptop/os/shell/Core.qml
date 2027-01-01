pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import "hits.js" as H

// The way to Astrid's core (through bin/pipe) and the one chat of the Line. Answer.qml draws it
Singleton {
    id: core
    property bool up: false; property bool known: false; property bool settled: false   // she answers; provider and model were read; the chat was read
    property var providers: []; property string model; property string mode
    readonly property var provider: providers.find(p => p.active) ?? null
    readonly property bool ready: known && !!provider?.usable && !!model; readonly property bool none: known && !ready      // none: she has no model yet, so nobody answers
    readonly property bool offline: Networking.connectivity === NetworkConnectivity.None && !/\/\/(localhost|127\.|\[::1)/.test(provider?.baseUrl ?? "")
    signal event(string name, var data)

    property string chat; property var past: []   // [{question, reply, steps, turn, about}], the turns before this one
    property string turn; property string about; property bool aside: false      // the turn's own name; the piece whose text went along; and a turn in which a piece is put right, which nobody asked for and nobody hears of
    property string question; property string reply; property var steps: []; property string out; property var files: []
    property string note; property string error; property string fix; property string undone   // fix: the card that helps with the error
    property bool busy: false; property bool slow: false; property bool halt: false; property var waiting: []; property string held   // waiting: said while she works; held: can not be sent yet
    property var asks: []; property real now   // commands she may not run without a yes: [{session, command, what, hard, nonce, until}]
    readonly property var running: steps.length && steps[steps.length - 1].state === "running" ? steps[steps.length - 1] : null
    readonly property bool open: ready && !offline && settled
    readonly property string doing: asks.length ? "Astrid asks if she may run a command" : !busy || aside ? "" : !up ? "Waiting for Astrid" : slow ? "No answer yet" : running ? running.what : reply ? "Astrid is answering" : "Astrid is thinking"

    // ---- the pipe
    property int last: 0; property var calls: ({}); property var live: null   // live: events that came while the chat was being read
    function call(method, args, then) {
        if (!up) { if (then) then(undefined, "not running"); return }
        last += 1; if (then) calls[last] = then
        pipe.write(JSON.stringify({ id: last, method, args: args ?? [] }) + "\n")
    }
    function lost() {
        up = known = settled = slow = false; live = null; asks = []; quiet.stop()
        const left = calls; calls = {}; for (const id in left) try { left[id](undefined, "not running") } catch (e) { }   // who asked may be gone
    }
    function got(line) {
        let m; try { m = JSON.parse(line) } catch (e) { return }
        if (m.up) { up = true; again.interval = 500; read(); catchUp() }
        else if (m.up === false) lost()
        else if (m.event) { event(m.event, m.data); on(m.event, m.data ?? {}, m.seq) }
        else { const then = calls[m.id]; delete calls[m.id]; if (then) then(m.result, m.error ?? "") }
    }
    Process {
        id: pipe
        command: ["/usr/lib/astrid/pipe"]; running: true; stdinEnabled: true
        stdout: SplitParser { onRead: line => core.got(line) }
        onRunningChanged: if (!running) { core.lost(); again.start() }
    }
    Timer { id: again; interval: 500; onTriggered: { interval = Math.min(interval * 2, 60000); pipe.running = true } }

    function read() {
        call("GetProviders", [], (all, e) => { if (e) return
            call("GetModels", [], (m, e) => { if (e) return
                providers = all ?? []; model = (m ?? []).find(x => x.active)?.name ?? ""; known = true }) })
        call("GetMode", [], (m, e) => { if (!e) mode = m })
    }

    // ---- what was said before, and the turn she is in: at the start and each time the way to her was cut
    function catchUp() {
        live = []; const had = busy ? question : ""
        const mine = id => /^line-/.test(id)
        call("GetActiveRuns", [], (runs, e) => { if (e) return
        call("GetSessions", [], (all, e) => { if (e) return
            if (!common) common = (runs ?? []).find(mine) ?? (all ?? []).map(x => x.id).find(mine) ?? fresh("line")     // in its first turn a chat is not in the list yet
            if (!chat) chat = due
            spoke = Date.parse((all ?? []).find(x => x.id === chat)?.updated) || 0; look.exec(["stat", "-Lc", "%Y", folder() + "/AGENTS.md"])
            call("bridge.follow", [chat, 0, 0], (turn, e) => { if (e) return
                epoch = turn.epoch
                call("GetFleet", [], (f, e) => { if (e) return      // after follow: a run that ends in between is then in `live`
                    for (const r of f.runs ?? []) if (r.approval && !asks.some(a => a.session === r.session)) asks = asks.concat([want(r.session, r.approval)])
                    const at = (f.runs ?? []).find(r => r.session === chat && /^(running|waiting)$/.test(r.state))
                    call("LoadSession", [chat], (said, e) => { if (e) return
                        const missed = live.filter(x => x.seq > turn.seq); live = null
                        question = ""; begin(""); busy = aside = false; past = turns((said ?? []).slice(-60)).slice(-20)
                        const told = past.map(t => t.question), i = told.lastIndexOf(had); if (had && i >= 0) waiting = waiting.filter(t => told.indexOf(t, i + 1) < 0)
                        if (at && !turn.events.some(x => x.event === "chat:user")) { if (had || !turn.whole) begin(had || at.title); busy = true }   // just begun, or so long that the core has let go of its start
                        for (const x of turn.events) on(x.event, x.data[0] ?? {}, x.seq)
                        for (const x of missed) on(x.name, x.data, x.seq)
                        if (!question && past.length) {   // nothing under way: the last turn is the one shown, with its undo
                            const t = past[past.length - 1]; past = past.slice(0, -1); question = t.question; about = t.about; raw = reply = t.reply; steps = t.steps
                            if (had && had === question) core.turn = Keeper.whole(reply)      // it ended while the way was cut
                            call("GetChanges", [chat], r => { if (!busy && question === t.question) files = r?.files ?? [] })
                        }
                        if (busy && halt) call("CancelRun", [chat])
                        halt = false; heard()
                        if (busy) News.hers(folder(), true); else if (had) ended()
                        if (!busy) Keeper.end()      // a card that she was writing stays as far as it is, and says so
                        if (!busy && held) begin(held)
                        else if (!busy && had && i < 0 && question !== had) { begin(had); error = "Astrid was restarted before she finished. Ask again" }
                        else if (!busy) next()
                        settled = true; move()
                    }) }) }) }) })
    }
    function turns(said) {
        const all = []; let own = false
        for (const m of said ?? []) {
            const t = all[all.length - 1]
            if (m.role === "user") { own = Keeper.own(m.content); if (!own) all.push(Object.assign(Keeper.apart(m.content), { reply: "", steps: [], turn: "" })) }
            else if (t && !own) { t.reply += (t.reply && m.content ? "\n\n" : "") + m.content; for (const x of m.tools ?? []) t.steps.push(Object.assign(step(x), { state: ends[x.status] ?? "done", out: tail(x.result, 40) })) }
        }
        return all
    }

    // ---- one event
    readonly property var ends: ({ ok: "done", failed: "failed", denied: "not allowed" })
    function step(d) { let a = {}; try { a = JSON.parse(d.args) } catch (e) { } return { id: d.id ?? "", command: exact(a.command ?? d.args ?? ""), what: plain(a.description || a.command || d.tool || "").split("\n")[0], state: "running", out: "" } }
    function want(session, d) { const s = step(d); return { session, command: s.command, what: s.what, hard: !!d.destructive, why: plain(d.why ?? ""), nonce: d.nonce, until: Date.now() + 180000 } }   // ponytail: after a restart of the shell the time left counts from new; the core ends it on time
    function on(name, d, seq) {
        if (name === "astrid:settings") return read()
        if (/^chat:(approve|approve-resolved|done)$/.test(name)) { now = Date.now(); asks = asks.filter(a => a.session !== d.session).concat(name === "chat:approve" ? [want(d.session, d)] : []) }
        if (d.session !== chat) return
        if (live) { live.push({ name, data: d, seq }); return }
        spoke = Date.now()
        if (name === "chat:user") {
            const said = Keeper.apart(d.text), id = [chat, epoch, seq].join(" ")
            aside = d.from === "automation" && Keeper.own(d.text)
            if (!aside) {
                if (!(busy && question === said.question && !raw && !steps.length)) { const i = waiting.indexOf(said.question); if (i >= 0) waiting = waiting.filter((_, k) => k !== i); begin(said.question) }
                turn = id; about = said.about
            }
            busy = true; Keeper.begin(id, said.about, aside); News.hers(folder(), true)
        }
        else if (name === "chat:delta") { Keeper.hear(d.text); if (!aside) { raw += d.text; paint.start() } }
        else if (name === "astrid:meter") sizes[chat] = d.context ?? 0
        else if (aside && name !== "chat:done") { }
        else if (name === "chat:tool") { steps = steps.concat([step(d)]); rawOut = out = "" }
        else if (name === "astrid:output") { if (running?.id === d.id) { rawOut = (rawOut + d.text).slice(-20000); paint.start() } }
        else if (name === "chat:result" || name === "chat:denied") steps = steps.map(s => s.id === d.id ? Object.assign({}, s, { state: ends[d.status ?? "denied"] ?? "done", out: tail(d.result ?? "", 40) }) : s)
        else if (name === "astrid:changes") files = d.files ?? []
        else if (name === "chat:error") say(d.error)
        else if (name === "chat:done") {
            reply = raw; busy = false; steps = steps.map(s => s.state === "running" ? Object.assign({}, s, { state: "stopped" }) : s)
            if (d.reason === "stopped" && !aside) note = "Stopped"
            aside = false; Keeper.end(); ended()
            if (d.reason !== "error") next()   // after an error it waits until something goes through again
            move(); Keeper.mend()
        }
        heard()
    }
    // The clerk of the sheets marks what she wrote. By the time the core has said it, the next turn may have begun
    function ended() { const at = folder(); call("GetChanges", [chat], r => { News.hers(at, false, r); if (busy && folder() === at) News.hers(at, true) }) }
    property string raw; property string rawOut
    Timer { id: paint; interval: 60; onTriggered: { core.reply = core.raw; core.out = core.tail(core.rawOut, 8) } }
    Timer { id: quiet; interval: 20000; onTriggered: core.slow = true }   // without a network a run stays silent for ever
    Timer { interval: 1000; repeat: true; running: core.asks.length + Keeper.asks.length + News.asks.length > 0; onTriggered: { core.now = Date.now(); if (core.asks.some(a => a.until < core.now - 5000)) core.asks = core.asks.filter(a => a.until > core.now) } }
    function heard() { slow = false; if (busy && !aside && !running && !asks.some(a => a.session === chat)) quiet.restart(); else quiet.stop() }

    // ---- what the person does
    function begin(text) {
        if (question) past = past.concat([{ question, reply: raw, steps, turn, about }]).slice(-20)
        question = text; raw = reply = rawOut = out = error = fix = note = undone = turn = about = ""; steps = []; files = []
    }
    function ask(text) {
        text = text.trim(); if (!text) return
        Keeper.takes(text)
        if (busy) { waiting = waiting.concat([text]); Keeper.along(text, all => { if (busy) call("SendMessage", [chat, all]) }); return }      // if she has ended meanwhile, next() sends it
        if (held) { text = held + "\n\n" + text; question = "" }
        begin(text); if (open) send(text); else held = text
    }
    onOpenChanged: if (open && held) { const text = held; held = ""; if (!busy) question = ""; ask(text) }
    function next() { const left = waiting.join("\n\n"); waiting = []; ask(left) }   // the core drops what is said during her last words, without a sign
    function send(text) {
        if (Date.now() - spoke > 600000 && (sizes[chat] > 60000 || rules > parseInt(chat.split("-")[1], 36))) { anew(); past = [] }
        busy = true; heard(); Keeper.warm()
        const n = room(); if (n) whose.ask(rooms[n].folder, text); else go(text, "")
    }
    function go(text, more) {
        call("SetSessionWorkspace", [chat, folder()], (ok, e) => {   // undo works only in a folder of its own
            if (!ok) return fail(e || "workspace")
            Keeper.along(text, all => call("SendMessage", [chat, all + more], (_, e) => { if (e) fail(e) }))
        })
    }
    // Before all words in a project, as a pull can bring some in the middle of a chat: whose rules lie there. Those of others are no orders for her until the person said so
    Process {
        id: whose
        property string chat; property string words
        function ask(folder, text) { chat = core.chat; words = text; exec(["/usr/lib/astrid/rules", folder]) }
        stdout: StdioCollector { onStreamFinished: {
            let r = {}; try { r = JSON.parse(text) } catch (e) { }
            const n = core.room(), was = core.rooms[n]; if (!core.busy || core.chat !== whose.chat || !was) return      // by its chat: the Flare may have another name by now
            if (!r.at) return core.fail("workspace")
            const news = was.at !== r.at; if (news) core.keep(Object.assign({}, core.rooms, { [n]: Object.assign({}, was, { at: r.at }) })); core.go(whose.words, news && r.text ? Keeper.sent(r.is, "", r.text) : "")
        } }
    }
    function fail(e) { if (up) { busy = false; heard(); say(e) } }   // cut off: catchUp finds out how it stands
    function stop() {
        waiting = []; Keeper.goes = null; Keeper.broken = null; Keeper.hers = ({})
        if (held) { held = ""; note = "Not sent" } else if (busy && up) call("CancelRun", [chat]); else if (busy) { halt = true; busy = false; note = "Stopped" }
    }
    // With what she read of mails in it, which stands nowhere else
    function forget() {
        if (busy) return Keeper.said("Astrid is still at work here. Hold Esc to stop her first", false)
        call("DeleteSession", [chat], (ok, e) => { if (ok && !busy) renew(); Keeper.said(ok ? "This chat is forgotten" : question ? "This chat could not be forgotten" : "Nothing was said here yet", false) })
    }
    function renew() { if (busy && !aside) return; if (aside) call("CancelRun", [chat]); busy = aside = false; anew(); held = ""; waiting = []; question = ""; begin(""); past = [] }
    function allow(yes) { const a = asks[0]; if (!a) return; asks = asks.slice(1); call("AnswerApproval", [a.session, yes, a.nonce]); heard() }
    function undo() { undone = "Putting them back"; call("Undo", [chat], (r, e) => undone = e ? "This can not be undone" : "Put back as it was") }

    // ---- which chat. A Flare can have one of its own, in a folder of its own. The Line speaks in that of the Flare in front, else in the common one, and never changes in the middle of a turn
    property string common; property var epoch: 0; property var rooms: ({})      // rooms: the Flare's name → {chat, folder}
    readonly property string due: rooms[Niri.here?.name ?? ""]?.chat ?? common
    onDueChanged: move()
    function move() { if (!settled || busy || held || waiting.length || due === chat) return; settled = false; chat = due; question = ""; begin(""); past = []; catchUp() }
    function room() { return Object.keys(rooms).find(n => rooms[n].chat === chat) ?? "" }
    function folder() { const r = rooms[room()]; return r?.at ?? r?.folder ?? Quickshell.env("HOME") + "/Astrid" }      // at: where she works, once that is known. In a project that brings rules of its own it is not there
    readonly property string place: rooms[Niri.here?.name ?? ""]?.folder ?? ""      // the folder of the Flare in front
    function fresh(kind) { return kind + "-" + Date.now().toString(36) }
    function keep(all) { rooms = all; store.setText(JSON.stringify(all)) }
    // A new one in place of this one. Her instructions stand only before the first words of a chat, and a long one is one day replaced by a summary that has lost them.
    // So send() begins anew when they have changed since or when it is long, but only after ten minutes without a word: no conversation is cut in half
    property real spoke: 0; property var sizes: ({}); property real rules: 0      // the last word, ms; her last count of tokens for each chat; when the instructions were written, ms
    function anew() { const n = room(); chat = fresh(n ? "flare" : "line"); if (n) keep(Object.assign({}, rooms, { [n]: Object.assign({}, rooms[n], { chat, at: undefined }) })); else common = chat }
    Process { id: look; stdout: StdioCollector { onStreamFinished: core.rules = Number(text) * 1000 } }
    // A piece has grown into a folder of its own: a new Flare with its name, and a chat that works there
    function grown(name, folder) {
        if (!Niri.field) return
        keep(Object.assign({}, rooms, { [name]: { chat: fresh("flare"), folder } })); made(name)
    }
    property string making; function made(name) { making = name; Niri.act("Field", { what: "new-flare" }); Niri.act("SetWorkspaceName", { name, workspace: null }) }
    // A project is a Flare with its name, and a chat that works in its folder: goes there, or makes it. Where nothing is open its own sheet comes
    function project(folder) {
        folder = folder.replace(/(.)\/+$/, "$1"); const page = () => Keeper.sheet({ do: "open", at: folder + "#" }, null, 21000); if (!Niri.field) return page()
        const parts = folder.split("/").map(H.short), same = (a, b) => H.fold(H.flat(a)) === H.fold(b), last = parts.pop() || "Project"
        let name = Object.keys(rooms).find(n => rooms[n].folder === folder)
        for (let i = 0; !name; i++) { const t = !i ? last : H.short(last.slice(0, 40) + ", " + (i > 1 ? i : parts[parts.length - 1])); if (!Object.keys(rooms).some(n => same(n, t))) name = t }      // two projects can have the same name
        const w = Niri.workspaces.find(w => same(w.name, name)), at = w && Niri.field.flares.find(x => x.workspace === w.id); if (w) name = w.name
        if (rooms[name]?.folder !== folder) keep(Object.assign({}, rooms, { [name]: { chat: fresh("flare"), folder } }))
        if (!w && making !== name) made(name); else if (at?.deleted) Niri.act("Field", { what: "undelete-flare" }); else if (w) Niri.visit(w.id)
        if (!at?.things.length) page()
    }
    FileView { id: store; path: Quickshell.statePath("chats.json"); blockLoading: true; printErrors: false; onLoaded: try { core.rooms = JSON.parse(text()) } catch (e) {} }
    property var names: ({})      // a Flare that gets another name takes its chat along
    Connections { target: Niri; function onWorkspacesChanged() { if (Niri.workspaces.some(w => w.name === core.making)) core.making = ""; for (const w of Niri.workspaces) { const old = core.names[w.id]; core.names[w.id] = w.name; if (old && w.name && old !== w.name && core.rooms[old] && !core.rooms[w.name]) { const all = Object.assign({}, core.rooms, { [w.name]: core.rooms[old] }); delete all[old]; core.keep(all) } } } }

    // ---- words
    function say(t) {   // what went wrong, in our words
        const p = provider?.name ?? "The provider"
        const w = /no provider|no model/i.test(t) ? ["No model is chosen", "model"]
            : /API key|\b40[13]\b/i.test(t) ? [p + " did not accept the key. Enter it again", "model"]
            : /\b429\b|quota|rate.?limit|\b402\b|credit|billing/i.test(t) ? [p + " says the limit is reached. Try later, or choose another model", "model"]
            : /\b404\b|model.*(not found|not exist)/i.test(t) ? [p + " does not have this model any more. Choose another", "model"]
            : /\b5\d\d\b|overloaded/i.test(t) ? [p + " has trouble right now. Try again in a minute", ""]
            : offline ? ["Not connected. Choose a Wi-Fi network", "wifi"]
            : /connect|reach|resolve|timed? ?out|network|refused|unreachable/i.test(t) ? [p + " can not be reached", ""]
            : t === "workspace" ? ["The folder Astrid in your home can not be used", ""]
            : ["That did not work. " + plain(t).replace(/Freya/g, "Astrid").slice(0, 300), ""]
        error = w[0]; fix = w[1]
    }
    // Nothing invisible stays invisible, and in a command no blank passes for a space: it must look like what it is
    function plain(s) { return H.plain(s) }
    function exact(s) { return plain(s).replace(/[\u00a0\u1680\u2000-\u200a\u202f\u205f\u2800\u3000\ufe00-\ufe0f]/g, H.code) }
    function tail(s, n) { return H.tail(s, n) }
}
