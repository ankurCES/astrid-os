//@ pragma ShellId astrid-lock
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pam
import Quickshell.Wayland

// The lock screen, a process of its own. Only PAM opens it: there is no function for that, and there must never be one
ShellRoot {
    id: root
    property bool held: false; property string said; property string secret; property int wait
    signal woke()
    settings.watchFiles: false    // a reload while locked could open the screen
    // a password that is still being checked must not open what was locked after it
    function engage() { stop(); sees = ""; waits = text(hangs).split("\n")[0]; if (pam.active) drop("Locked again. Type your password once more"); flag.setText("locked"); held = true; inuse.reload(); visit.reload(); lock.locked = true; woke() }
    function opens() { root.held = false; lock.locked = false; flag.setText(""); plain = false }    // in this order: a crash in between locks once more, and leaves nobody in front of a dead screen
    function drop(why) { pam.abort(); secret = ""; said = why }

    // Has text in it as long as the screen is locked, so that the next process locks again after a crash. The same words are not written anew, so its time is that of the beginning (bin/uses)
    FileView { id: flag; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-locked"; blockLoading: true; blockWrites: true; printErrors: false }
    // What listens or watches meanwhile. The Line writes it down, as nobody sees the Line now
    FileView { id: inuse; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-used"; watchChanges: true; printErrors: false; onFileChanged: { reload(); waitForJob() } }
    // Who else is in this computer. bin/uses writes it down
    FileView { id: visit; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-visit"; watchChanges: true; printErrors: false; onFileChanged: { reload(); waitForJob(); if (peeks.running) root.peek() } }        // with who.json in the same moment, or one guest is named twice
    Component.onCompleted: if (flag.text()) { plain = true; engage() }
    // What hangs behind the windows is here too, once every screen is covered. Not when this began locked: the process before it may have died of just that
    property bool plain: false; FileView { id: hung; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/wallpaper.json"; printErrors: false }
    IpcHandler {
        target: "lock"
        function engage(): bool { root.engage(); return true }
        function secure(): bool { return lock.secure }    // every screen is covered
        function look(): bool { root.look(); return true }    // somebody is here: the lid was opened, the laptop woke
    }

    // While this covers the screen, the door is told that whoever looks from outside stands on it, and it says what hangs on the password and for whom the laptop was left open. Root and the door write these files
    property string waits; property string left; property string inside; property string same      // left: that it was left open. inside: who is in there now, and until when. same: what bin/uses says of that one
    function text(f) { f.reload(); f.waitForJob(); return f.text() }
    function read(f) { try { return JSON.parse(text(f)) } catch (e) { return null } }
    function clock(t) { return new Date(t * 1000).toLocaleTimeString(Qt.locale("en_US"), "h:mm AP") }
    FileView { id: opened; path: "/etc/astrid/door"; watchChanges: true; printErrors: false; onFileChanged: reload() }      // there while the page is open. Without it nothing here wakes
    FileView { id: page; path: "/run/astrid/door/who.json"; printErrors: false }
    FileView { id: hangs; path: "/run/astrid-root/waits"; printErrors: false }
    FileView { id: open_; path: "/run/astrid-root/left.json"; printErrors: false }
    Socket { id: gate; path: "/run/astrid/door/door.sock" }
    Timer {
        id: peeks; interval: 1000; repeat: true; triggeredOnStart: true; running: lock.secure && (opened.loaded || root.waits !== ""); onTriggered: root.peek(); onRunningChanged: if (!running) root.waits = root.left = root.inside = root.same = ""      // the page is closed, or the next lock begins
    }
    function peek() {
        if (!opened.loaded) { root.waits = root.text(hangs).split("\n")[0]; root.left = root.inside = root.same = ""; return }      // a new face waits for the password too
        const l = root.read(page)?.who ?? []; if (l.length) { gate.connected = true; for (const g of l) gate.write(JSON.stringify({ do: "seen", id: g.id }) + "\n"); gate.flush() }
        root.waits = root.text(hangs).split("\n")[0]
        // Whoever this says "seen" for is named from the same line, whatever else hangs. That can be more than is true for some seconds, never less
        const o = root.read(open_), now = Date.now() / 1000, good = o?.since <= now && now < o.until, of = how => l.find(g => g.device === o.id && g.does === how), g = good && (of("works") ?? of("looks"))
        root.left = !good || g ? "" : `Left open for ${o.name} until ${root.clock(o.until)}, ${o.window === "all" ? "everything" : "only " + o.thing}`
        root.same = !g ? "" : `${g.name} ${g.does === "looks" ? "looks at" : g.thing === "the whole screen" ? "works on" : "works in"} ${g.thing || "this computer"}`; root.inside = g ? `${root.same}. Left open for it until ${root.clock(o.until)}` : ""
    }

    WlSessionLock {
        id: lock
        onSecureStateChanged: if (root.held) again.start()
        WlSessionLockSurface {
            color: door.color
            Door {
                id: door
                anchors.fill: parent; theme: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/astrid/theme"; said: root.said; sees: root.sees; way: root.way; live: root.live; bare: root.plain; face: root.known && !root.waits; waits: root.waits; busy: pam.active; safe: lock.secure && !root.plain; art: safe ? root.read(hung) : null; used: [inuse.text(), root.inside, visit.text() === root.same ? "" : visit.text().replace(root.same && root.same + ". ", ""), root.left].filter(Boolean).join(". ")
                onTyping: root.said = root.sees = ""; onLooked: root.known || root.waits || pam.active ? root.look() : root.sees = faces.text().trim() ? 'No face is saved yet. Type your password, then press Super+Space and type "face unlock"' : "Type your password"       // a press on the diamond never stays without an answer
                onEntered: (name, password) => { root.said = ""; root.wait = 0; root.secret = password; if (!pam.start()) root.said = "Passwords cannot be checked right now" }
                Connections { target: root; function onWoke() { door.tick(); door.take() } }
            }
        }
    }
    // dark after 30 s without a key. Here and not in astrid-idle, because a video that keeps the screen awake must not do so behind the lock
    IdleMonitor { enabled: lock.secure; timeout: 30; respectInhibitors: false; onIsIdleChanged: if (isIdle) Quickshell.execDetached(["niri", "msg", "action", "power-off-monitors"]); else root.look() }
    // niri refuses a lock for up to a second after another one died halfway
    Timer { id: again; interval: 300; onTriggered: if (root.held && !lock.locked) lock.locked = true }

    PamContext {
        id: pam
        config: "astrid-lock"
        onPamMessage: {
            if (responseRequired) { respond(root.secret); root.secret = "" }
            else root.wait = (/^\((\d+)/.exec(message) || [0, root.wait])[1]    // pam_faillock: "(3 minutes left to unlock)"
        }
        onCompleted: result => {
            root.secret = ""
            if (result === PamResult.Success) { root.stop(); root.opens() }
            else if (result === PamResult.Error) root.said = "Passwords cannot be checked right now"
            else { const why = root.said = root.wait ? `Too many wrong passwords. Wait ${root.wait} minute${root.wait > 1 ? "s" : ""}` : "Wrong password"; Qt.callLater(() => root.look(why)) }        // the right person may have slipped on a key, and of anybody else there is a face then (face/faced.py)
        }
    }
    // The face, beside the password and never instead of it (face/faced.py). It looks when somebody is here: a key or a movement after the screen went dark, the lid, Enter without a password. Not as the screen locks: whoever locks it is still sitting there
    property string sees; readonly property bool known: /:/.test(faces.text()); FileView { id: faces; path: "/run/astrid-face/ready"; watchChanges: true; printErrors: false; onFileChanged: reload() }
    // way, live: what the diamond shows of it (Head.qml). The pictures come from the service itself, beside PAM: without them it looks all the same, and what they say opens nothing
    property string way: "rest"; property var live: null
    Socket { id: eyes; path: "/run/astrid/face.sock"; parser: SplitParser { onRead: line => { if (root.way !== "look") return; try { const m = JSON.parse(line); if (m.pic) root.live = m; else if (m.is) root.way = m.is === "yes" ? "yes" : "no" } catch (e) { } } } }
    function look(wrong) {        // wrong: why it looks, a password that was not right
        if (!held || !lock.secure || !known || waits || glance.active || pam.active || green.running || way !== "rest") return
        said = wrong || ""; sees = "Looking for you"; live = null; way = "look"; eyes.connected = false; eyes.connected = true; eyes.write('{"do":"watch"}\n'); eyes.flush(); glance.says = ""; if (!glance.start()) { stop(); sees = "" }
    }
    function stop() { glance.abort(); green.stop(); red.stop(); eyes.connected = false; way = "rest"; live = null }
    PamContext {
        id: glance
        property string says; config: "astrid-face"
        onPamMessage: if (!responseRequired) says = message
        onCompleted: result => {
            if (result === PamResult.Success) { if (pam.active) pam.abort(); root.secret = root.sees = ""; root.way = "yes"; green.start() }
            else if (root.way === "no") { root.sees = ""; red.start() } else { root.stop(); root.sees = says }
        }
    }
    Timer { id: green; interval: 450; onTriggered: { root.stop(); root.opens() } }        // so long it is seen that it was the right one. Locked again meanwhile: it stays locked
    Timer { id: red; interval: 1000; onTriggered: { root.stop(); root.sees = glance.says } }
    Timer { interval: 30000; running: pam.active; onTriggered: root.drop("That took too long. Try again") }
}
