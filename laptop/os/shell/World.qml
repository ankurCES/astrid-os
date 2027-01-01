import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// The world, behind all Flares. The picture itself is a process of its own, world-view.qml, which is started here when somebody goes that far away. Until its first frame this keeps the ground and the pointer. The keys stay here all the time and are passed on: whenever they go to another window, Qt loses those of the next 10 to 30 ms.
// Other screens stay black: a projector never shows where somebody lives. If the picture hangs it is ended, and Escape works again
Scope {
    id: w
    readonly property bool open: Niri.field?.distance === 2; property bool drawn: false; property bool covered: false; property bool lost: false      // drawn: the picture is there. covered: and has the pointer. lost: it hung, or did not come
    readonly property string own: (Quickshell.screens.find(s => /^(eDP|LVDS|DSI)/.test(s.name)) ?? Quickshell.screens.find(s => s.name === Niri.output) ?? Quickshell.screens[0])?.name ?? ""
    property string on: ""; property var kept: []; property string wanted: ""; property var stood: null        // on: the screen it was opened on; kept: keys that came before the picture; wanted: an address to show; stood: how it was left, only in memory
    // Who is in here, and the sentence about them, as os/bin/uses counts it
    readonly property var who: ({ guests: Facts.guests, inside: Facts.inside }); onWhoChanged: tell({ who })

    // `line world [ADDRESS]`
    function show(address) { wanted = address || ""; for (let n = Niri.field?.distance ?? 2; n < 2; n++) Niri.act("Field", { what: "further" }); if (drawn) hand() }
    function hand() { if (wanted) tell({ show: wanted }); tell({ keys: kept }); wanted = ""; kept = [] }
    function key(e) { e.accepted = true; const k = [e.key, e.modifiers, e.text, e.isAutoRepeat]; if (drawn) tell({ keys: [k] }); else if (e.key !== Qt.Key_Escape) kept.push(k); else if (!e.isAutoRepeat) Niri.act("Field", { what: "back" }) }
    function unit(...words) { Quickshell.execDetached(["systemctl", "--user", ...words, "astrid-world-view.service"]) }
    function start() { unit("start", "--no-block") }
    onOpenChanged: { drawn = lost = false; kept = []; if (!open) { up = false; return wanted = "" } first.restart(); slow.restart() }
    // First the keys alone: a surface as large as the screen and a new program would hold them up for 40 ms
    property bool up: false; Timer { id: first; interval: 10; onTriggered: if (w.open) { w.on = w.own; w.up = true; w.tell({ on: w.on }); w.start() } }
    onDrawnChanged: { covered = false; if (drawn) cover.restart(); else cover.stop() }
    Timer { id: cover; interval: 150; onTriggered: w.covered = true }
    Timer { id: slow; interval: 8000; onTriggered: if (w.open && !w.drawn) w.lost = true }
    Connections { target: Quickshell; function onScreensChanged() { if (w.open && !Quickshell.screens.some(s => s.name === w.on)) { w.on = w.own; w.drawn = false; w.tell({ on: w.on }) } } }

    // ---- the picture. It comes to this address
    property var picture: null
    function tell(m) { if (picture?.connected) { picture.write(JSON.stringify(m) + "\n"); picture.flush() } }
    function heard(s, line) {
        const m = Keeper.parsed(line)
        if (m.hello) { of.path = ""; of.path = "/proc/" + Number(m.hello) + "/cgroup"; if (picture?.connected || !/\/astrid-world-view\.service\s*$/.test(of.text())) return; picture = s; return tell({ on: open ? on : "", who, stood }) }
        if (s !== picture) return
        if (m.there) { drawn = open; if (drawn) { lost = false; hand() } }
        else if (m.left) stood = m.left
        else if (m.here) { asked = false; dead.stop() }
        else if (m.out) for (const g of m.out) Facts.out(g)
    }
    // It gets the keys and the names of who is in here, so it has to be the unit that was started here. The number is what the program says of itself: this keeps out who comes by chance, and is no wall between programs of one person
    FileView { id: of; blockAllReads: true; printErrors: false }
    SocketServer {
        active: true; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/world-view.sock"
        handler: Socket {
            id: s
            parser: SplitParser { onRead: m => w.heard(s, m) }
            // It ends by itself a minute after somebody left. If that was just now, it is started again
            onConnectedChanged: if (!connected && w.picture === s) { w.picture = null; w.asked = false; dead.stop(); if (w.drawn) w.lost = true; else if (w.open && !w.lost) w.start(); w.drawn = false }
        }
    }

    // Whether it still answers is asked only while somebody presses or moves something, once a second, never at rest
    property bool asked: false
    function ask() { if (!drawn || asked) return; asked = true; dead.restart(); tell({ ask: 1 }) }
    IdleMonitor { id: hands; enabled: w.drawn; timeout: 1; respectInhibitors: false }
    Timer { running: w.drawn && !hands.isIdle; interval: 1000; repeat: true; triggeredOnStart: true; onTriggered: w.ask() }
    Timer { id: dead; interval: 1900; onTriggered: { w.lost = true; w.drawn = w.asked = false; w.unit("kill", "-s", "KILL") } }

    // Who takes the keys. Too small to see, and there from the first step back: to put up a surface takes longer than the first letter after Super+Z twice, and from the start it would cost 5 MB. One on each screen, as the keys go to the screen in front
    Variants {
        model: Quickshell.screens
        PanelWindow {
            required property ShellScreen modelData
            screen: modelData; visible: (Niri.field?.distance ?? 0) > 0; implicitWidth: 1; implicitHeight: 1; color: "transparent"; exclusionMode: ExclusionMode.Ignore; anchors { top: true; left: true } mask: Region { }
            WlrLayershell.namespace: "astrid-world-keys"; WlrLayershell.layer: WlrLayer.Top; WlrLayershell.keyboardFocus: w.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            Item { anchors.fill: parent; focus: true; Keys.onPressed: e => w.key(e) }
        }
    }
    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: win
            required property ShellScreen modelData
            readonly property bool own: w.on === modelData.name
            // It comes and goes with the Flares, which the engine moves in the same time. The picture does the same by itself
            property real there: w.up ? 1 : 0; Behavior on there { NumberAnimation { duration: 260; easing.type: Easing.OutQuad } }
            screen: modelData; visible: there > 0 && !(own && (w.covered || w.picture && !w.open)); color: Qt.alpha(Tokens.ground, there); exclusionMode: ExclusionMode.Ignore
            anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.namespace: "astrid-world"; WlrLayershell.layer: WlrLayer.Top
            mask: Region { item: w.open ? all : null }
            Item { id: all; anchors.fill: parent }
            // Inside the line that marks what is chosen everywhere, and only once the Flares are out of its way
            Item {
                anchors.centerIn: parent; width: said.width + 120; height: said.height + 88; opacity: Math.max(0, win.there * 2 - 1); visible: win.own
                Text { id: said; anchors.centerIn: parent; text: w.lost ? "The world does not answer. Esc goes back" : "Everything is where you left it"; color: Tokens.ink; font { family: Tokens.face; pixelSize: 30; letterSpacing: -0.4 } Accessible.role: Accessible.StaticText; Accessible.name: text }
                Spots.Ring { anchors.fill: parent; radius: Tokens.round }
            }
            Text { visible: !win.own; anchors.centerIn: parent; opacity: Math.max(0, win.there * 2 - 1); text: "The world is on the laptop's own screen"; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } Accessible.role: Accessible.StaticText; Accessible.name: text }
        }
    }
}
