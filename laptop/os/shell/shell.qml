//@ pragma ShellId astrid
//@ pragma StateDir $BASE/astrid
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// What stands around the windows, on every screen: the islands at the top, the mark at the bottom, and the Line on the one with the keyboard
ShellRoot {
    id: root
    Line { id: line }
    Field { id: field; line: line }
    Flares { id: flares; line: line }
    Point { id: point }
    World { id: world }
    Tour { id: tour; line: line; quick: root.tops.some(x => x.open === "right") }
    // Over a fullscreen program only who listens or watches, what asks and how it went, what Astrid does, what was just started, a level that changes, and hands free with the key that ends it. Otherwise its picture can go straight to the screen
    readonly property bool above: line.open || line.asks || line.wants || line.reading !== "" || line.told !== "" && line.told === line.went || line.hers !== "" || line.opening !== "" || line.level >= 0 || line.voice.free || changed.running && (Facts.used || Facts.visit) !== ""
    // News wait while others may hear or see them, while a program fills the screen, a question stands or a sentence that is no news, or nobody is there
    Binding { target: News; property: "shut"; value: Facts.used !== "" || line.asks || line.wants || line.told !== "" && line.told !== News.words || Keeper.alone || Quickshell.screens.some(s => field.full(s)) }
    // Who listens or watches is named there for a while whenever that changes. After that the mark alone stays, for as long as it goes on
    Timer { id: changed; interval: 4000 }
    Connections { target: Facts; function onLiveChanged() { inuse.setText(Facts.used); if (Facts.live) changed.restart() } function onVisitChanged() { if (Facts.visit) changed.restart() } }
    FileView { id: inuse; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-used"; preload: false; blockWrites: true; printErrors: false; Component.onCompleted: setText("") }      // for the lock screen, a program of its own

    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: win
            required property ShellScreen modelData
            readonly property var tops: top.item; readonly property bool here: line.screen === modelData?.name; readonly property bool keyless: line.keyless      // Entry.qml looks at it
            screen: modelData; color: "transparent"; exclusionMode: ExclusionMode.Ignore
            anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.namespace: "astrid-line"
            // Taken away, not put on a layer below: Qt draws when the engine asks for a picture, and a surface that nobody sees is asked once a second, so a level or the open Line would come that late
            visible: (line.open ? here : root.above) || !field.full(modelData); WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: line.open && !line.keyless && here || tops?.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            // As large as the screen from the beginning: it opens within a frame, and a press outside reaches it. Closed, only the mark, the islands and the cards take presses
            mask: Region { item: tops?.open || line.open && !line.keyless ? all : line.open ? line : middle; regions: [Region { item: win.tops?.front.visible ? win.tops.front : null }, Region { item: win.tops?.mid.visible ? win.tops.mid : null }, Region { item: win.tops?.quick.visible ? win.tops.quick : null }, Region { item: win.tops?.news ?? null }] }
            // Of glass the engine blurs what is below each of them, and nothing else of this window
            component Pane: Region { property Item of: null; property bool on: !!of?.visible; item: on ? of : null }
            BackgroundEffect.blurRegion: Tokens.glass ? panes : null
            Region { id: panes; regions: [Pane { of: win.tops?.front ?? null; radius: of?.open ? 24 : 18 }, Pane { of: win.tops?.mid ?? null; radius: of?.open ? 24 : 18 }, Pane { of: win.tops?.quick ?? null; radius: of?.open ? 24 : 18 }, Pane { of: line; on: line.open && win.here; radius: Tokens.panel }, Pane { of: win.tops?.note(0) ?? null; radius: 18 }, Pane { of: win.tops?.note(1) ?? null; radius: 18 }, Pane { of: win.tops?.note(2) ?? null; radius: 18 }, Pane { of: win.tops?.note(3) ?? null; radius: 18 }] }
            onHereChanged: if (here) line.parent = all
            Component.onCompleted: if (here) line.parent = all

            Homes { on: modelData }
            Item {
                id: all
                anchors.fill: parent
                MouseArea { anchors.fill: parent; enabled: line.open || !!win.tops?.open; acceptedButtons: Qt.AllButtons; onPressed: { if (win.tops) win.tops.open = ""; line.close() } }
                // The mark, and around it the keys while Super is held: this is the only thing somebody new was told. From afar they always stand there, as its own keys go without Super. The card Keys has them all
                Item {
                    id: rest
                    visible: !(line.open && win.here); width: Math.min(900, parent.width - 48); height: 36
                    anchors { bottom: parent.bottom; bottomMargin: 11; horizontalCenter: parent.horizontalCenter }
                    readonly property bool far: Niri.field?.distance === 1 && !line.naming; readonly property bool keys: field.names || far
                    component Keys: Row { property var list; spacing: 16; anchors.verticalCenter: parent.verticalCenter; visible: rest.keys; Repeater { model: list; Hint { required property string modelData; text: modelData } } }
                    Keys { anchors { right: middle.left; rightMargin: 12 } list: rest.far ? ["Arrows choose", "Enter in"] : ["Space open", "W close", "Tab back", "1-9 go", "A quick"] }
                    Keys { visible: rest.keys && middle.x + middle.width + 12 + width <= rest.width; anchors { left: middle.right; leftMargin: 12 } list: rest.far ? ["F2 name", "Del delete", "Esc back"] : ["Enter two", "F wide", "Z afar", "N new", "L lock"] }
                    Item {
                        id: middle
                        x: rest.width / 2 - 38; width: 76; height: 36
                        Glow { lit: line.lit || (Facts.used || Facts.visit) !== "" || over.near }
                        Mark { x: 16; y: 8; lit: line.lit || (Facts.used || Facts.visit) !== "" }
                        // Near for a moment after each movement: under a pointer that lies still, or is hidden, the light would mean nothing
                        MouseArea { id: over; property bool near: false; onPositionChanged: { near = true; still.restart() } onExited: near = false; Timer { id: still; interval: 1500; onTriggered: over.near = false } anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.pressed(win.modelData.name) }
                        Accessible.role: Accessible.Button; Accessible.name: ["Open the Line", line.say].filter(Boolean).join(". "); Accessible.onPressAction: line.show("", win.modelData.name)
                    }
                }
                // By name, so that it has the Line before it looks at it
                Loader { id: top; anchors.fill: parent; Component.onCompleted: setSource("Islands.qml", { line: line, on: win.modelData }); onLoaded: root.tops = root.tops.concat(item); Component.onDestruction: root.tops = root.tops.filter(x => x !== item); Binding { target: top.item; property: "full"; value: field.full(win.modelData) } }
            }
        }
    }
    // The mark alone, lit, for as long as the microphone, the camera or the screen is in use: over a fullscreen program, and over whatever else a program lays above the Line, as our engine keeps this surface in front. It stays there with the sentence too, so that at no moment it is missing.
    // A fullscreen picture does not go straight to the screen meanwhile. That is the price of showing it always
    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: eye
            required property ShellScreen modelData
            screen: modelData; color: "transparent"; exclusionMode: ExclusionMode.Ignore; implicitWidth: 76; implicitHeight: 36
            anchors.bottom: true; margins.bottom: 11; visible: (Facts.used || Facts.visit) !== "" && !(line.open && line.screen === modelData.name)
            WlrLayershell.namespace: "astrid-mark"; WlrLayershell.layer: WlrLayer.Overlay
            Rectangle { anchors { fill: parent; margins: 2 } radius: 16; color: field.full(eye.modelData) ? Tokens.line : "transparent" }
            Mark { x: 16; y: 8; lit: true }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.pressed(eye.modelData.name); Accessible.role: Accessible.Button; Accessible.name: [Facts.live, Facts.visit, "Open the Line"].filter(Boolean).join(". "); Accessible.onPressAction: root.pressed(eye.modelData.name) }
        }
    }
    // Nothing gets dark, locks or sleeps by itself while the cup is lit. The engine counts that only for a surface that is on the screen, so this one, a single clear point, stays in front also of a program that fills it
    Variants { model: Awake.on ? Quickshell.screens.slice(0, 1) : []; PanelWindow { id: eyelid; required property ShellScreen modelData; screen: modelData; color: "transparent"; exclusionMode: ExclusionMode.Ignore; implicitWidth: 1; implicitHeight: 1; anchors { top: true; left: true } mask: Region {} WlrLayershell.namespace: "astrid-awake"; WlrLayershell.layer: WlrLayer.Overlay; IdleInhibitor { window: eyelid; enabled: true } } }
    property var tops: []
    function island(name) { const t = tops.find(x => x.on?.name === Niri.output) ?? tops[0]; if (!t) return; const was = t.open; for (const x of tops) x.open = ""; if (line.open) line.close(); if (name !== was) t.turn(name) }
    function pressed(screen) { if (Niri.output !== screen) Niri.act("FocusMonitor", { output: screen }); line.show("", screen) }
    Connections { target: Niri; function onFree() { line.voice.turn() } }      // Super+Shift+Space: the engine says it, and only for a key that somebody pressed. Any program could start one that says so
    Connections { target: Quickshell; function onScreensChanged() { if (!Quickshell.screens.some(s => s.name === line.screen)) { line.close(); line.screen = Quickshell.screens[0]?.name ?? "" } } }

    // One command per line, one line of JSON back
    function command(m) {
        const cut = m.indexOf(" "), word = cut < 0 ? m : m.slice(0, cut), rest = cut < 0 ? "" : m.slice(cut + 1).trim().slice(0, 4000)
        if (word === "toggle") line.toggle()
        else if (word === "free") { if (rest === "off") line.voice.turn(true); else line.must("Hands free works again after you sign out and in") }      // a program may only end it. The key itself asks for this only while an older engine still runs
        else if (word === "close") line.close()
        else if (word === "open") line.show(rest)
        else if (word === "name") { if (flares.afar && !line.open && Niri.at) flares.begin(Niri.here.id); else line.show("Name this Flare ") }
        else if (word === "ask" && rest) line.ask(rest)
        else if (word === "island") { if (!/^(left|middle|right)$/.test(rest)) return { error: "left, middle or right" }; root.island(rest) }
        else if (word === "awake") { const h = { off: 0, on: -1, "1": 1, "3": 3 }[rest]; if (h === undefined) return { error: "on, off, 1 or 3" }; Awake.keep(h) }
        else if (word === "card") { if (!line.openCard(rest)) return { error: "no such card" } }
        else if (word === "show" && rest === "brightness") Facts.brightness()
        else if (word === "acting" && rest) line.does(rest)
        else if (word === "say") line.must(rest)
        else if (word === "reads" && rest) line.reads(rest)
        else if (word === "about" && rest.startsWith(root.folder + "/about-") && !rest.includes("/..")) { if (line.asks) return { error: "A question is open" }; paper.path = ""; paper.path = rest; const o = Keeper.parsed(paper.text()); Quickshell.execDetached(["rm", "-f", "--", rest]); if (typeof o.words !== "string" || typeof o.text !== "string") return { error: "nothing to show" }; line.about(o) }
        else if (word === "find" && rest) line.sheet("find:" + rest, "Everything")
        else if (word === "project" && rest[0] === "/") Core.project(rest)
        else if (word === "term") {      // in the folder of the Flare, else in that of the sheet in front
            if (!line.needed) line.close()        // or what is typed for the terminal would go into the Line
            const foot = at => Niri.spawn(["sh", "-c", 'cd "$0" 2>/dev/null; exec foot', at || Quickshell.env("HOME")])
            if (Core.place || Niri.windows.find(w => w.id === Niri.focused)?.app_id !== "astrid-sheet") foot(Core.place); else Keeper.sheet({ do: "folder" }, r => foot(r.folder), 1000)
        }
        else if (word === "mail") News.mail()
        else if (word === "world") world.show(rest)
        else if (word === "tour") { line.close(); tour.begin() }
        else if (word === "offer") News.offer(rest)
        else if (word === "sheets") News.watch()
        else if (word === "point") { if (!point.show(rest)) return { error: "that is no place on the screen" } }
        else if (word === "stop") line.stop()
        else if (word === "state") return Object.assign(line.report(), { names: flares.afar ? flares.shown : field.shown, naming: flares.naming > 0, island: root.tops.find(x => x.open)?.open ?? "", awake: Awake.hours, tour: tour.on ? tour.at : "" })
        else return { error: "no such command" }
        return { ok: true }
    }
    readonly property string folder: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid"
    FileView { id: paper; blockAllReads: true; printErrors: false }
    // With "halted" from the start, as the card of a camera can only watch a file that is there (bin/halt)
    Process { running: true; command: ["sh", "-c", 'mkdir -pm700 "$0"; [ -e "$0/halted" ] || : > "$0/halted"', root.folder]; onExited: server.active = true }
    // Quickshell keeps every connection it had, 2 KB each, until the server ends
    property int calls: 0
    Timer { id: quiet; interval: 2000; onTriggered: { root.calls = 0; server.active = false; server.active = true } }
    SocketServer {
        id: server
        path: root.folder + "/line.sock"
        handler: Socket { id: s; parser: SplitParser { onRead: m => { s.write(JSON.stringify(root.command(m.trim())) + "\n"); s.flush(); if (++root.calls > 500) quiet.restart() } } }
    }
}
