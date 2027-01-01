pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import "hits.js" as H

// What comes by itself: a mail, a file from Firefox, a stick, a Wi-Fi with a page of its own, and what the clerk of the sheets asks the person. The closed Line says each once, and for a minute it is a row of the open one
Singleton {
    id: n
    readonly property string run: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/"

    // ---- said once. Not while others may listen or look on, a program fills the screen, or nobody is there: then it waits, and what waited is one sentence. The rows are there all the time
    property bool shut: false; signal taken(words: string)
    property var list: []; property var late: []; property var now: []      // the rows, the newest first: {key, name, note, hit, until}, until 0: not said yet; the sentences that wait, and those that are being said
    readonly property string words: now.length ? sentence(now) : ""
    onShutChanged: Qt.callLater(turned)      // later, as what is said is part of what shut hangs on
    function turned() { if (!shut) speak(); else if (now.length) { taken(words); late = now.concat(late); now = [] } }
    function say(words) { late.push(words); if (!shut) speak() }
    function sentence(l) { return (l.length > 1 ? l.length + " things came. The last: " : "") + l[l.length - 1] }
    function speak() { if (!late.length) return; now = late; late = []; six.restart(); Keeper.said(words, false); list = list.map(x => x.until ? x : Object.assign({}, x, { until: Date.now() + 60000 })) }
    function tell(key, words, note, hit, lasts) { drop(key); const l = [{ key: "news:" + key, name: words, note, hit, until: lasts ? Infinity : 0 }, ...list]; list = l.filter(x => x.until === Infinity).concat(l.filter(x => x.until !== Infinity)).slice(0, 5); if (Date.now() - told < 1500) late = now.concat(late); told = Date.now(); say(words) }
    property real told: 0      // what comes in one moment is one sentence, or only the last was ever read
    function forget(x) { list = list.filter(y => y !== x) }
    function drop(key) { list = list.filter(x => x.key !== "news:" + key) }
    Timer { id: six; interval: 6000; onTriggered: n.now = [] }
    // What somebody else calls themselves or a file: short, so that our words behind it are always seen, and without the signs that our own sentences have
    function called(t, most) { return H.brief((typeof t === "string" ? t : "").replace(/[:+"“”„]/g, " "), most) || "Somebody" }

    // One that listens for as long as it is worth it, and comes back when the other end was away
    component Ear: Scope {
        id: ear
        property string path; property bool on: true; property int pause: 500; readonly property bool there: s.connected
        signal heard(m: var)
        function send(o) { s.write(JSON.stringify(o) + "\n"); s.flush() }
        onOnChanged: { pause = 500; if (!on) s.connected = false }
        Socket { id: s; path: ear.path; parser: SplitParser { onRead: line => { ear.pause = 500; ear.heard(Keeper.parsed(line)) } } onConnectedChanged: if (connected) ear.send({ do: "listen" }) }
        Timer { running: ear.on && !s.connected; repeat: true; interval: ear.pause; onTriggered: { ear.pause = Math.min(60000, ear.pause * 2); s.connected = true } }
    }

    // ---- mail. Without an account the service ends itself, and `line mail` says when there is one
    function mail() { post.on = false; post.on = true }
    Ear {
        id: post
        path: Quickshell.env("ASTRID_MAIL_SOCK") || "/run/astrid/mail.sock"      // the variable is for tests
        onHeard: m => {
            if (m.none) post.on = false
            // The digits of a code are never here: others can look on
            const x = m.new; if (x && typeof x.id === "string") {
                if (x.code) n.tell("mail " + x.id, "A code came from " + n.called(x.who, 40), "Copies it", { key: "code", name: "Code", at: "mail:", word: "open", ids: [x.id] })
                else if (/^(answer|people|look|codes)$/.test(x.pile)) n.tell("mail " + x.id, n.called(x.who, 32) + " wrote" + (typeof x.subject === "string" && x.subject ? ": " + H.flat(x.subject).slice(0, 200) : ""), "Opens it", { key: "mail", name: "Mail", at: "mail:" + x.id })
            }
            const how = H.flat(m.sent?.note).slice(0, 300); if (how && !(n.shut && how === "Sending")) n.say(how)
        }
    }
    readonly property bool posts: post.there      // it says itself how a letter went
    Connections { target: Networking; function onConnectivityChanged() { if (post.there && Networking.connectivity === NetworkConnectivity.Full) post.send({ do: "now" }) } }      // also after the lid was closed

    // ---- Firefox
    Ear {
        path: n.run + "web.sock"; on: Niri.windows.some(w => /^(org\.mozilla\.)?firefox$/i.test(w.app_id))
        onHeard: m => {
            const x = m.loaded ?? m.broken; if (typeof x?.file !== "string" || x.file[0] !== "/") return
            const cut = x.file.lastIndexOf("/"), all = n.called(x.file.slice(cut + 1), 200), name = all.length > 40 ? all.slice(0, 28) + "…" + all.slice(-11) : all, folder = x.file.slice(0, cut) || "/"
            n.tell("file " + x.file, name + (m.loaded ? " is in " + n.called(folder.slice(folder.lastIndexOf("/") + 1), 24) : " did not arrive whole"), "Shows its folder", { key: "folder", name, at: folder })
        }
    }

    // ---- the world. Its store ends when nobody asks, and nothing here keeps it: who brings something touches a file beside its socket, and only then somebody listens, for half a minute
    readonly property string world: Quickshell.env("ASTRID_WORLD_SOCK") || "/run/astrid/world.sock"      // the variable is for tests
    FileView { path: n.world.replace(/\.sock$/, "/new"); watchChanges: true; printErrors: false; onFileChanged: reload(); onLoaded: { far.on = true; half.restart() } }
    Timer { id: half; interval: 30000; onTriggered: far.on = false }
    Ear {
        id: far
        path: n.world; on: false
        onHeard: m => {
            const x = m.new, q = m.is_it_yours, id = /^[\w.-]{1,80}$/
            if (id.test(x?.machine ?? "")) Keeper.ask({ do: "about", id: "device/" + x.machine }, r => {
                const miles = Number(x.miles) || 0, photos = Math.floor(Number(x.photos) || 0), all = [miles ? "one drive of " + (miles < 10 ? miles.toFixed(1).replace(".0", "") : Math.round(miles)) + (miles === 1 ? " mile" : " miles") : "", photos ? photos === 1 ? "one photo" : photos + " photos" : ""].filter(Boolean)
                if (all.length) n.tell("world " + x.machine, n.called(Array.isArray(r.road) ? r.road[r.road.length - 1]?.[0] : "", 40) + ": " + all.join(" and ") + (all.length > 1 || photos > 1 ? " are here" : " is here"), "Opens it", { key: "world", name: "World", at: "world:" + (/^\d{4}-\d\d-\d\d$/.test(x.day) ? "day/" + x.day : "device/" + x.machine) })
            }, 5000, n.world)
            // Enter asks once more, and only that yes counts
            if (id.test(q?.id ?? "")) { const name = n.called(q.name, 40), hit = (word, ids) => ({ key: "yours " + q.id, name, at: "world:devices", word, ids: [q.id].concat(ids) }); n.tell("yours " + q.id, q.way === "cable" ? name + " is new here. Is it yours, and do you carry it yourself?" : "Something new writes into your repository: " + name + ". Is it yours?", "Enter answers, Ctrl+Delete says no", Object.assign(hit("yours", [q.way === "cable" ? "cable" : "repository", name]), { no: hit("not-yours", []) }), true) }
        }
    }
    // `world show ADDRESS`: a row, and nothing opens by itself. It has the words that Astrid has, not the street: she can look at the screen
    function offer(at) {
        if (!/^world:(device\/[\w.-]{1,80}|day\/\d{4}-\d\d-\d\d|(place|drive|photo)\/\d{1,9})$/.test(at)) return false
        Keeper.ask({ do: "about", id: at.slice(6), for: "model" }, r => { if (Array.isArray(r.road)) { const name = called(r.road[r.road.length - 1]?.[0], 60); tell("offer", "Astrid has something to show you in the world", name, { key: "offer", name, at: at.replace(":", ":show/") }) } }, 5000, world); return true
    }

    // ---- a face that the lock did not know. It waits until the screen is open again
    readonly property int strangers: Facts.tries?.new ?? 0
    onStrangersChanged: {
        if (!strangers) return drop("tries")
        const at = new Date(Facts.tries.at * 1000), day = at.toDateString() === new Date().toDateString() ? "" : Qt.formatDate(at, "MMM d") + ", "
        tell("tries", (strangers > 1 ? "The lock turned away " + strangers + " faces. The last: " : "The lock turned away a face: ") + day + at.toLocaleTimeString(Qt.locale("en_US"), "h:mm AP"), "Shows who it was", { key: "card:tries", name: "Who tried to unlock", at: "card:tries" }, true)
    }

    // ---- a Wi-Fi that wants somebody to sign in first
    readonly property string gate: Facts.portal
    onGateChanged: if (gate) tell("gate", called(gate, 32) + " asks you to sign in", "Opens its page", { key: "gate", name: "its page", at: "http://neverssl.com" }, true); else drop("gate")

    // ---- a stick or a board that was plugged in. The kernel says which, the clerk what it is called and what opens it: "drive:" and the number of what is on it, "serial:" and its name. It says nothing for days, so it would not notice that the shell is gone
    Process { running: true; command: ["setpriv", "--pdeathsig", "TERM", "udevadm", "monitor", "--udev", "--property", "--subsystem-match=block", "--subsystem-match=tty"]; stdout: SplitParser { onRead: l => { const m = l.match(/^(ACTION|DEVNAME|ID_FS_UUID)=(.*)/); if (!m) return; if (m[1] === "ACTION") n.plugs.push({}); if (n.plugs.length) n.plugs[n.plugs.length - 1][m[1]] = m[2]; soon.restart() } } }
    property var plugs: []; function plug(p) { const at = (p.DEVNAME ?? "").replace(/^\/dev\//, ""); return [p.ID_FS_UUID || at, at].map((x, i) => ["drive:", "serial:"][i] + x) }
    Timer { id: soon; interval: 1500; onTriggered: {
        const all = n.plugs, came = all.filter(p => p.ACTION === "add").reduce((l, p) => l.concat(n.plug(p)), []); n.plugs = []; for (const p of all) if (p.ACTION === "remove") for (const k of n.plug(p)) n.drop(k)
        if (came.length) Keeper.sheet({ do: "names" }, r => { for (const h of Array.isArray(r.rows) ? r.rows : []) if (came.includes(h?.key)) n.tell(h.key, n.called(h.name, 40) + " is plugged in", H.flat(h.note), h) })
    } }

    // ---- what the clerk asks before something that has no way back. It calls when it has a question, and ends when it is not needed, so nobody here comes back by himself
    property var asks: []      // as those of the keeper of pieces: [{id, words, lines, hard, until}]
    signal pressed()           // the question follows a key of the person in a sheet, or a row of the Line
    property real sent: 0      // when the Line told the clerk to do something
    function watch() { clerk.connected = true }
    function answer(id, yes) { asks = asks.filter(a => a.id !== id); tellClerk({ do: yes ? "yes" : "no", id }) }
    function tellClerk(o) { clerk.write(JSON.stringify(o) + "\n"); clerk.flush() }
    Socket {
        id: clerk
        path: Keeper.sheets
        onConnectedChanged: if (connected) { n.tellClerk({ do: "watch" }); if (Core.busy) n.hers(Core.folder(), true) } else n.asks = []
        parser: SplitParser { onRead: line => {
            const m = Keeper.parsed(line), a = m.ask
            if (typeof a?.id === "string") {
                Core.now = Date.now()
                n.asks = n.asks.filter(x => x.id !== a.id).concat({ id: a.id, words: H.flat(a.words).slice(0, 300), lines: (Array.isArray(a.lines) ? a.lines : []).slice(0, 12).map(t => H.flat(t)), hard: !!a.hard, always: false, needs: "", until: a.until * 1000 })
                if (Date.now() - n.sent < 5000 || !Core.busy && Niri.windows.some(w => w.id === Niri.last && w.app_id === "astrid-sheet")) n.pressed()
            }
            if (m.asked) n.asks = n.asks.filter(x => x.id !== m.asked.id)
            if (m.error) Keeper.said(H.flat(m.error), true)
        } }
    }
    // Astrid's turn in a folder begins or ends. The clerk wants to know what she wrote; while it does not run only that is worth waking it for
    function hers(folder, on, made) {
        const files = (made?.files ?? []).map(x => x.path), m = Object.assign({ do: "hers", folder, on }, files.length ? { files, patch: made.patch ?? "" } : {})
        if (clerk.connected) tellClerk(m); else if (files.length) Keeper.sheet(m, () => {})
    }
}
