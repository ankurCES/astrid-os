import QtQuick
import Quickshell
import Quickshell.Io
import ".."

Card {
    id: c
    title: "Screen"
    property var out: null; property real light: 0      // 0: not read yet, below: there is none
    property var now: null; property var before: null; property int secs: 0      // the scale and rate it has; while you decide, what it goes back to and in how many seconds
    readonly property var mode: out?.modes[out.current_mode] ?? null
    readonly property var rates: mode ? out.modes.filter(m => m.width === mode.width && m.height === mode.height).map(m => m.refresh_rate).sort((a, b) => b - a).filter((r, i, all) => !i || whole(r) !== whole(all[i - 1])) : []     // 59.94 and 60 are one
    function whole(rate) { return Math.round(rate / 1000) }
    function named(rate) { return `${mode.width}x${mode.height}@${(rate / 1000).toFixed(3)}` }
    function put(to) {
        const say = (...w) => Quickshell.execDetached(["niri", "msg", "output", out.name, ...w])
        if (to.scale !== now.scale) say("scale", String(to.scale)); if (to.rate !== now.rate) say("mode", named(to.rate))
        now = to; again.restart()
    }
    function attempt(to) { if (to.scale === now.scale && to.rate === now.rate) return; if (!before) before = now; secs = 10; put(to); yes.forceActiveFocus() }
    function back() { if (before) put(before); before = null }
    // niri forgets what it was told when it starts again, so what is kept is also written down, a line for each screen
    function keep() {
        before = null; const me = `output ${JSON.stringify(out.name)} `
        kept.setText(kept.text().split("\n").filter(l => l && !l.startsWith(me)).concat(`${me}{ scale ${now.scale}; mode ${JSON.stringify(named(now.rate))}; }`, "").join("\n"))
    }
    Component.onDestruction: back()
    onVisibleChanged: if (visible) lamp.running = true; else back()
    FileView { id: kept; path: Quickshell.env("HOME") + "/.config/astrid/screen.kdl"; blockLoading: true; blockWrites: true; printErrors: false }
    Process { id: look; command: ["niri", "msg", "--json", "focused-output"]; stdout: StdioCollector { onStreamFinished: { let o = null; try { o = JSON.parse(text) } catch (e) { } if (c.before && o?.name !== c.out.name) return; c.out = o?.logical ? o : null; if (c.mode) c.now = { scale: o.logical.scale, rate: c.mode.refresh_rate } } } }
    Process { id: lamp; running: true; command: ["/usr/lib/astrid/light", "get"]; stdout: StdioCollector { onStreamFinished: { const n = parseInt(text); c.light = n > 0 ? n / 100 : -1 } } onRunningChanged: if (!running) look.running = true }
    Process { id: dim; property real next: -1; onExited: if (next >= 0) go(); function go() { const n = Math.round(next * 100); next = -1; exec(["/usr/lib/astrid/light", n + "%"]) } }   // one at a time, the last one counts
    Timer { id: again; interval: 400; onTriggered: look.running = true }
    Timer { interval: 1000; repeat: true; running: !!c.before; onTriggered: { if (--c.secs <= 0) c.back() } }

    Card.Level { visible: c.light > 0; text: "Brightness"; value: c.light; least: 0.01; note: Math.round(c.light * 100) + "%"; onMoved: to => { c.light = to; dim.next = to; if (!dim.running) dim.go() } }
    Card.Say { visible: !!c.before; text: "Keep this? It goes back in " + c.secs + (c.secs === 1 ? " second" : " seconds"); color: Tokens.gold; Accessible.role: Accessible.AlertMessage }
    // Not in the first second: an Enter held too long would say yes by itself
    Row { visible: !!c.before; spacing: 10; bottomPadding: 10; Hex { id: yes; text: "Keep"; onPressed: if (c.secs < 10) c.keep() } Hex { text: "Go back"; onPressed: c.back() } }
    Card.Say { visible: !!c.now; text: "Size of everything" }
    Row {
        visible: !!c.now; spacing: 10; bottomPadding: 6
        // Without a light to set, one begins on the size in use
        Repeater { model: [1, 1.25, 1.5, 1.6, 1.75, 2]; Hex { onLitChanged: if (lit && c.light <= 0 && !c.before) Qt.callLater(() => forceActiveFocus()); required property real modelData; lit: Math.abs((c.now?.scale ?? 0) - modelData) < 0.01; text: Math.round(modelData * 100) + "%"; Accessible.name: "Size " + text + (lit ? ", in use" : ""); onPressed: c.attempt({ scale: modelData, rate: c.now.rate }) } }
    }
    Card.Say { visible: c.rates.length > 1; text: "Pictures per second. More is smoother, fewer save the battery" }
    Flow {     // some screens have twenty
        width: parent.width; visible: c.rates.length > 1; spacing: 10; bottomPadding: 6
        Repeater { model: c.rates; Hex { required property int modelData; lit: !!c.now && c.whole(c.now.rate) === c.whole(modelData); text: c.whole(modelData); Accessible.name: text + " pictures per second" + (lit ? ", in use" : ""); onPressed: c.attempt({ scale: c.now.scale, rate: modelData }) } }
    }
    Card.Press { activeFocusOnTab: !!c.now; text: "Turn the screen off now"; note: "Any key turns it on"; onPressed: { Quickshell.execDetached(["sh", "-c", "sleep 1; niri msg action power-off-monitors"]); c.done() } }   // a second, so that letting go of the key does not wake it
}
