import QtQuick
import Quickshell
import Quickshell.Io

// Changes to the system that wait for a yes. Only Super+Y on the real keyboard can give it, never something on this screen
Column {
    id: r
    property var pending: null; property var working: null; property var history: []
    readonly property bool asking: pending !== null
    readonly property string title: pending?.title ?? ""; readonly property string send: "Send this letter"; readonly property bool letter: title === send; readonly property bool other: pending?.other ?? false      // other: a keyboard is connected that does not count, over the air for example
    readonly property real held: pending?.held ?? -1
    property int seconds: 0; property int pause: 1000
    readonly property string path: Quickshell.env("ASTRID_ROOT_SOCK") || "/run/astrid/root.sock"      // the variable is for tests
    signal said(text: string); signal did(title: string)          // one sentence about how it went; and what was done
    property string missing          // a page where something has to be turned on first, as the helper says it: https at Tailscale
    readonly property string to: letter ? "send" : /^Let .+ in$/.test(title) ? "let it in" : opens ? "leave it open" : "allow"
    readonly property bool opens: title.startsWith(leave); readonly property string leave: "Leave the laptop open for "
    spacing: 8; topPadding: 4; bottomPadding: 6

    function count() { seconds = pending ? Math.max(0, Math.ceil(pending.until - Date.now() / 1000)) : 0 }
    function refuse() { if (pending) one({ do: "refuse", id: pending.id }) }
    function look() { one({ do: "states" }) }
    function propose(action, args) { one({ do: "propose", action: action, args: args }) }
    function one(o) { const s = order.createObject(r, { text: JSON.stringify(o) }); s.connected = true }

    Socket {
        id: watch
        path: r.path; connected: true
        parser: SplitParser { onRead: line => {
            const m = JSON.parse(line)
            if ("pending" in m) { r.pause = 1000; r.pending = m.pending; r.count() }
            if ("working" in m) r.working = m.working
            if (m.result && !m.result.code) r.did(m.result.title)
            // That it is left open now stands on the lock screen, all the time. Who comes back does not need to hear it once more
            if (m.result && !(m.result.title === r.send && News.posts) && !(m.result.title.startsWith(r.leave) && !m.result.code)) r.said(m.result.title + ": " + (m.result.note || (m.result.code ? "did not work" : "done")))
        } }
        onConnectedChanged: if (connected) { write('{"do":"watch"}\n'); flush() } else { r.pending = null; r.working = null }
    }
    Timer { running: !watch.connected; repeat: true; interval: r.pause; onTriggered: { r.pause = Math.min(60000, r.pause * 2); watch.connected = true } }
    Timer { running: r.asking && r.visible; interval: 1000; repeat: true; triggeredOnStart: true; onTriggered: r.count() }
    Component {
        id: order
        Socket {
            id: s
            property string text
            path: r.path
            parser: SplitParser { onRead: line => { const m = JSON.parse(line); if (m.states) r.history = m.states; if (m.error || m.done && !m.id) { r.missing = /^https:/.test(m.at) ? m.at : ""; r.said(m.error || m.note || "Done") } if (m.states || m.error || m.ok || m.done || /refused|expired/.test(m.state)) s.connected = false } }
            onConnectedChanged: if (connected) { write(text + "\n"); flush() } else destroy()
            onError: { if (/"propose"/.test(text)) r.said("Nothing here can change the system right now"); destroy() }
        }
    }

    // Who gets a letter stands above it, the command below what it changes, and the four figures of a device that asks to be let in are large, as they have to be compared: the helper sends at most twelve lines, so none of them pushes it far
    component Command: Rectangle {
        readonly property bool figures: /^\d( \d){3}$/.test(command.text)
        width: r.width; height: command.height + 20; color: Tokens.raise
        Text { id: command; x: 10; y: 10; width: parent.width - 20; text: r.pending?.command ?? ""; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere; color: r.letter || parent.figures ? Tokens.ink : Tokens.soft; font { family: r.letter ? Tokens.face : Tokens.mono; pixelSize: parent.figures ? 30 : r.letter ? 15 : 13 } }
    }
    Command { visible: r.letter }
    Column { width: r.width; spacing: r.letter ? 2 : 8; topPadding: r.letter ? 4 : 0; Repeater {
        model: r.pending?.lines ?? []
        Text { required property string modelData; width: r.width; text: modelData; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: r.letter && modelData[0] === '"' ? Tokens.soft : Tokens.ink; lineHeight: 1.25; font { family: Tokens.face; pixelSize: 15 } }
    } }
    Command { visible: !r.letter && !!r.pending?.command }
    Accessible.role: Accessible.AlertMessage; Accessible.name: title + ". " + (pending?.lines ?? []).join(". ") + ". Hold Super and Y for one second to " + to + (other ? ", on this computer's own keyboard or on one with a cable" : "") + ". Escape refuses."
}
