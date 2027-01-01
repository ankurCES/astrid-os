//@ pragma ShellId astrid-wallpaper
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.UPower
import Quickshell.Wayland

// What is behind everything: one thing made of letters, faint, that sways or plays, and every ten minutes another one. A process of its own, so that the shell never waits for it. bin/wallpaper makes the things and is how one chooses
ShellRoot {
    id: w
    settings.watchFiles: false
    readonly property string config: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/astrid/"
    FileView { id: word; path: w.config + "theme"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }
    readonly property bool day: /^light/.test(word.text()); readonly property bool glass: / glass\s*$/.test(word.text())
    property color ground: day ? "#e6e9ef" : "#0b0c10"; Behavior on ground { ColorAnimation { duration: 180 } }

    // ---- which one
    property var now: null; property var next: null; property bool goes: false; readonly property bool changing: goes || there < 1
    function read(f) { try { return JSON.parse(f.text()) ?? {} } catch (e) { return {} } }
    FileView { id: choice; path: w.config + "wallpaper.json"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload(); onTextChanged: w.look() }
    readonly property bool stays: !!read(choice).stay; property int n: -1
    // off: nothing hangs there, and only glass still has its light
    property bool off: false
    function look() { const c = read(choice), k = c.n ?? 0, was = n; n = k; off = c.on === false; if (off) { now = next = null; goes = false; there = 0 } else if (was >= 0 && k !== was) make() }
    property bool again: false
    function make() { if (maker.running) again = true; else maker.running = true }
    Process {
        id: maker
        command: [Quickshell.env("ASTRID_WALLPAPER") || "/usr/lib/astrid/wallpaper", "draw"]
        stdout: StdioCollector { onStreamFinished: { let m = null; try { m = JSON.parse(text) } catch (e) { return } if (w.off) return; if (w.now) { w.next = m; w.goes = true } else w.now = m } }
        onExited: if (w.again) { w.again = false; Qt.callLater(w.make) }
    }
    Component.onCompleted: { look(); if (!off) make() }
    Timer { interval: 600000; repeat: true; running: !w.stays && !w.locked && !w.off; onTriggered: w.make() }

    // ---- it moves slowly, so twelve pictures a second are enough, and half of them behind a window. That takes 1.5 W: so on battery it moves only while no window is in front, and not at all while the laptop saves power or nobody sees it
    readonly property bool bare: !ToplevelManager.activeToplevel?.activated
    FileView { id: flag; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-locked"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }
    readonly property bool locked: flag.text().trim() !== ""; readonly property bool still: PowerProfiles.profile === PowerProfile.PowerSaver || UPower.onBattery && !bare
    property real t: Math.random() * 300; property real there: 0
    Timer {
        running: !!w.now && !w.locked && (!w.still || w.changing); repeat: true; interval: w.changing ? 40 : UPower.onBattery ? 125 : w.bare ? 83 : 167
        onTriggered: {
            w.t += interval / 1000
            if (w.goes) { w.there = Math.max(0, w.there - interval / 2400); if (!w.there) { w.goes = false; w.now = w.next; w.next = null } }
            else if (w.there < 1) w.there = Math.min(1, w.there + interval / 3600)
        }
    }

    Variants {
        model: Quickshell.screens
        PanelWindow {
            required property ShellScreen modelData
            screen: modelData; color: w.ground; exclusionMode: ExclusionMode.Ignore; anchors { top: true; bottom: true; left: true; right: true }
            mask: Region {}        // presses go through
            WlrLayershell.namespace: "astrid-wallpaper"; WlrLayershell.layer: WlrLayer.Background; WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            Loader { anchors.fill: parent; active: w.glass; sourceComponent: Glow { thing: w.now; day: w.day } }        // the light behind the glass
            Living { anchors.fill: parent; thing: w.now; t: w.t; there: w.there; day: w.day; much: w.day ? .5 : .55 }
        }
    }
}
