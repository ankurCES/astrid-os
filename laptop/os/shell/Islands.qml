import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Bluetooth
import Quickshell.Io
import Quickshell.Networking
import Quickshell.Services.Mpris
import Quickshell.Services.UPower
import Quickshell.Widgets
import "hits.js" as H

// What floats at the top of a screen. Left the window in front, in the middle the time and what goes on, right the quick actions, each of them opens; and below the middle what just came, as cards that one puts away
Item {
    id: t
    required property ShellScreen on; required property Line line; property bool full: false      // a program fills this screen
    property string open: ""; readonly property var opened: ({ left: front, middle: mid, right: quick })[open] ?? null
    signal chosen()      // something else has the keyboard from now on
    readonly property alias front: front; readonly property alias mid: mid; readonly property alias quick: quick; readonly property alias news: news; function note(i) { return notes.count > i ? notes.itemAt(i) : null }
    function turn(name) { open = open === name || !name ? "" : name }
    onOpenChanged: { if (open) Qt.callLater(() => t.opened?.forceActiveFocus()); if (open !== "middle") News.list = News.list.filter(x => !seen.includes(x.key) || x.until === Infinity); seen = open === "middle" ? line.stands.map(c => c.key) : [] }
    property var seen: []      // news that somebody had before their eyes need not come again
    onFullChanged: if (full) open = ""
    Connections { target: t.line; function onOpenChanged() { if (t.line.open) t.open = "" } }
    Keys.onEscapePressed: open = ""
    Keys.onUpPressed: go(false); Keys.onDownPressed: go(true)
    function go(forward) { const i = Window.activeFocusItem?.nextItemInFocusChain(forward); for (let p = i; p; p = p.parent) if (p === opened) return i.forceActiveFocus(Qt.TabFocusReason) }

    // As far from the sides of the screen as from its top. The engine keeps this strip free (field { top 56 })
    readonly property real edge: 10
    readonly property bool away: full || (Niri.field?.distance ?? 0) > 0      // from afar every Flare is seen, and none of its windows is the one in front

    component Word: Text { height: 34; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 13 } }
    // A sign that does something at once, or opens what has more of it
    component Sign: Item {
        id: s
        property string name; property string what; property color tone: Tokens.faint; property real size: 17; signal pressed()
        width: size; height: 34; Accessible.role: Accessible.Button; Accessible.name: what; Accessible.onPressAction: pressed()
        Icon { anchors.centerIn: parent; name: s.name; size: s.size; tone: over.containsMouse && s.tone === Tokens.faint ? Tokens.ink : s.tone }
        MouseArea { id: over; anchors { fill: parent; leftMargin: -6; rightMargin: -6 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: s.pressed() }
    }
    component Label: Item { property string text; property string note; width: parent?.width ?? 0; height: 30; Text { x: 2; anchors { bottom: parent.bottom; bottomMargin: 6 } text: parent.text; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } } Text { anchors { right: parent.right; rightMargin: 2; bottom: parent.bottom; bottomMargin: 6 } text: parent.note; textFormat: Text.PlainText; color: Tokens.faint; font { family: Tokens.mono; pixelSize: 12 } } }
    component Row_: Hit { width: parent?.width ?? 0; implicitHeight: 36; activeFocusOnTab: true; chosen: activeFocus; Keys.onReturnPressed: e => { if (!e.isAutoRepeat) pressed() } Keys.onSpacePressed: e => { if (!e.isAutoRepeat) pressed() } }

    // ---- the window in front, and the others of this Flare
    readonly property var space: Niri.workspaces.find(w => w.is_active && w.output === on?.name) ?? null; readonly property var flare: Niri.field?.flares.find(x => x.workspace === space?.id) ?? null
    readonly property var window: { const m = flare?.middle ?? [], id = m.includes(Niri.focused) ? Niri.focused : m.includes(Niri.last) ? Niri.last : m[0]; return Niri.windows.find(w => w.id === id) ?? null }
    readonly property bool waits: window?.app_id === "astrid-home"      // an outline, whose program is still to come
    function acts(what) { open = ""; Niri.act("FocusWindow", { id: window.id }); Niri.act("Field", { what }) }
    Island {
        id: front
        side: -1; at: t.edge; y: 10; wide: 372; room: t.height * 0.7; what: "Windows and Flares"; onPressed: t.turn("left"); open: t.open === "left"
        opacity: t.away || !t.flare ? 0 : 1; panel: Column {
            width: parent?.width ?? 0
            Repeater {
                model: [...t.flare?.things ?? []].sort((a, b) => (a.number ?? 99) - (b.number ?? 99))
                Row_ { required property var modelData; readonly property var w: Niri.windows.find(w => w.id === modelData.id); readonly property string title: Niri.titleOf(w); text: w?.app_id === "astrid-home" ? H.flat(w.title.split("\n")[0]) : Niri.nameOf(w) + (title && title !== Niri.nameOf(w) ? ", " + title : ""); note: modelData.number ? "Super+" + modelData.number : ""; onPressed: { t.open = ""; Niri.go(modelData.id) } }
            }
            Label { visible: flares.count > 1; text: "Flares" }
            Repeater {
                id: flares
                model: Niri.workspaces.filter(w => w.output === t.on?.name && Niri.field?.flares.some(x => x.workspace === w.id && !x.deleted && (x.things.length || w.is_active))).sort((a, b) => a.idx - b.idx)
                Row_ { required property var modelData; visible: flares.count > 1; text: Niri.flareOf(modelData.id) || "New Flare"; note: modelData.is_active ? "Here" : ""; onPressed: { t.open = ""; Niri.visit(modelData.id) } }
            }
            Item { width: 1; height: 8 }
            Row { spacing: 9; Hex { text: "New Flare"; onPressed: { t.open = ""; Niri.act("Field", { what: "new-flare" }) } } Hex { text: "All from afar"; onPressed: { t.open = ""; Niri.act("Field", { what: "further" }) } } }
        }
        Word { id: name; text: t.window ? t.waits ? H.flat(t.window.title.split("\n")[0]) : H.brief(Niri.nameOf(t.window), t.width < 1500 ? 14 : 24) : "Empty Flare"; color: t.window ? Tokens.ink : Tokens.soft }
        Word { readonly property string title: t.window && !t.waits ? Niri.titleOf(t.window) : ""; visible: title !== "" && title !== name.text && title !== t.window?.app_id && width > 20; text: title; color: Tokens.soft; elide: Text.ElideRight; width: Math.min(implicitWidth, 260, mid.x - t.edge - name.width - (t.window ? 156 : 60)) }
        Row { visible: t.window !== null; spacing: 11
            Sign { visible: (t.flare?.things.length ?? 0) > 1; name: "beside"; what: "Another window beside it"; onPressed: t.acts("pair") }
            Sign { name: "wide"; what: "The whole width"; onPressed: t.acts("wide") }
            Sign { name: "close"; what: "Close this window"; onPressed: Niri.spawn(["/usr/lib/astrid/shut", String(t.window.id)]) }
        }
    }

    // ---- the time and what goes on
    // The song that began last. Any program that plays tells of it the same way
    Variants { id: players; model: Mpris.players.values; Scope { required property var modelData; readonly property bool on: modelData?.isPlaying ?? false; property real at: 0; onOnChanged: at = Date.now(); Component.onCompleted: if (on) at = Date.now() } }
    readonly property var player: players.instances.filter(p => p.on || p.at).sort((a, b) => b.on - a.on || b.at - a.at)[0]?.modelData ?? null
    readonly property string song: player ? H.flat(player.trackTitle).slice(0, 120) || H.flat(player.identity) || "Music" : ""
    readonly property bool plays: player?.isPlaying ?? false; readonly property bool level: line.level >= 0
    // Gold is what calls or what Astrid does, rose whoever listens, watches or is in here
    readonly property color tone: line.seen || line.here ? Tokens.rose : Tokens.gold
    // Its window: Firefox writes its number into the name of the picture, and has more than one window; others are called as their program
    readonly property var source: { const p = player; if (!p) return null; const n = Number(/\/firefox-mpris\/(\d+)_/.exec(p.trackArtUrl ?? "")?.[1]), id = H.fold(p.desktopEntry ?? ""), l = Niri.windows.filter(w => n ? w.pid === n : id && H.fold(w.app_id) === id); return l.find(w => song && H.flat(w.title).includes(song)) ?? l[0] ?? null }
    function bring() { if (source) { open = ""; Niri.go(source.id) } }
    // Only a picture that is here already: an address from a player would be a way to ask for anything in the net
    component Cover: ClippingRectangle {
        color: Tokens.edge; readonly property bool there: file.status === Image.Ready
        Image { id: file; anchors.fill: parent; source: /^file:/.test(t.player?.trackArtUrl ?? "") ? t.player.trackArtUrl : ""; sourceSize { width: 144; height: 144 } fillMode: Image.PreserveAspectCrop; asynchronous: true }
        Icon { anchors.centerIn: parent; visible: file.status !== Image.Ready; name: "note"; size: Math.min(22, parent.width * 0.7); tone: Tokens.gold }
    }
    component Bars: Row {
        spacing: 2.5; property int step: 0; height: 12
        Timer { running: t.plays && mid.visible && !t.away; interval: 260; repeat: true; onTriggered: parent.step++ }
        Repeater { model: 4; Rectangle { required property int index; anchors.bottom: parent.bottom; width: 2.5; radius: 1.25; color: Tokens.gold; height: t.plays ? 4 + [3, 8, 1, 5, 7, 2, 6, 0][(parent.step * 3 + index * 5) % 8] : 3 } }
    }
    Island {
        id: mid
        // What the words in it may take, so that it covers neither the name and the signs on its left nor the quick actions: without its edges, the dot, the time, the bars and the bell
        readonly property real free: Math.max(60, t.width - 2 * t.edge - 2 * Math.max(name.width + 156, quick.goal + 12) - 119 - (t.plays ? 70 : 0) - (t.line.stands.length ? 45 : 0))
        at: t.width / 2; y: 10; wide: 400; room: t.height * 0.8; what: [t.line.goes, Facts.time, t.line.stands.length ? t.line.stands.length + " messages" : ""].filter(Boolean).join(". "); onPressed: t.turn("middle"); open: t.open === "middle"
        opacity: t.full && !t.line.goes && !t.level || t.open === "left" && x < t.edge + 376 || t.open === "right" && x + width > t.width - t.edge - 376 ? 0 : 1      // on a small screen an open panel needs its place
        panel: Column {
            width: parent?.width ?? 0
            Item { width: parent.width; height: 44
                Text { x: 2; text: Facts.time; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 30; letterSpacing: -1.2 } }
                Text { anchors { right: parent.right; rightMargin: 2; baseline: parent.bottom; baselineOffset: -13 } text: Qt.formatDate(Facts.now, "dddd, MMMM d"); color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
            }
            Text { visible: text !== ""; width: parent.width; bottomPadding: 10; leftPadding: 2; text: t.line.goes; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: t.tone; font { family: Tokens.face; pixelSize: 15 } }
            // What plays, whoever plays it. A press on it brings its window
            Rectangle {
                id: tune
                readonly property real long: t.player?.lengthSupported ? t.player.length : 0; readonly property real now: Math.max(0, Math.min(long, t.player?.position ?? 0)); readonly property bool timed: long > 0 && long < 360000 && (t.player?.positionSupported ?? false)
                function clock(s) { const m = Math.floor(s / 60), h = Math.floor(m / 60), two = n => String(n).padStart(2, "0"); return (h ? h + ":" + two(m % 60) : m) + ":" + two(Math.floor(s % 60)) }
                visible: t.player !== null; width: parent.width; height: timed ? 122 : 94; radius: Tokens.round; color: Tokens.raise
                Timer { running: t.plays && tune.timed; interval: 1000; repeat: true; triggeredOnStart: true; onTriggered: t.player.positionChanged() }
                Item {
                    id: shows
                    x: 11; y: 11; width: parent.width - 145; height: 72; activeFocusOnTab: t.source !== null; Accessible.role: Accessible.Button; Accessible.name: "Shows the player. " + t.song; Accessible.onPressAction: t.bring(); Keys.onReturnPressed: t.bring()
                    Cover { id: art; width: 72; height: 72; radius: 10; border { width: shows.activeFocus ? 2 : 0; color: Tokens.gold } }
                    Column { x: 86; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 86
                        Text { width: parent.width; elide: Text.ElideRight; wrapMode: Text.Wrap; maximumLineCount: 2; text: t.song; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.face; pixelSize: 15; weight: Font.Medium } }
                        Text { width: parent.width; elide: Text.ElideRight; visible: text !== ""; text: H.flat(t.player?.trackArtist).slice(0, 80); textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 13 } } }
                    MouseArea { anchors.fill: parent; enabled: t.source !== null; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: t.bring() }
                }
                Row { anchors { right: parent.right; rightMargin: 12; verticalCenter: shows.verticalCenter } spacing: 4
                    Press { name: "back"; what: "The song before"; enabled: t.player?.canGoPrevious ?? false; onPressed: t.player.previous() }
                    Press { name: t.plays ? "pause" : "play"; what: t.plays ? "Pause" : "Play"; onPressed: t.player.togglePlaying() }
                    Press { name: "next"; what: "The next song"; enabled: t.player?.canGoNext ?? false; onPressed: t.player.next() } }
                Item {
                    id: along
                    visible: tune.timed; x: 12; y: 91; width: parent.width - 24; height: 24; activeFocusOnTab: visible && (t.player?.canSeek ?? false)
                    function to(s) { if (t.player?.canSeek) t.player.position = Math.max(0, Math.min(tune.long - 1, s)) }
                    Accessible.role: Accessible.Slider; Accessible.name: "Place in the song, " + tune.clock(tune.now) + " of " + tune.clock(tune.long); Accessible.onIncreaseAction: to(tune.now + 10); Accessible.onDecreaseAction: to(tune.now - 10)
                    Keys.onLeftPressed: to(tune.now - 10); Keys.onRightPressed: to(tune.now + 10)
                    Text { id: gone; anchors.verticalCenter: parent.verticalCenter; text: tune.clock(tune.now); color: along.activeFocus ? Tokens.blue : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } }
                    Text { id: rest; anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: tune.clock(tune.long); color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } }
                    Rectangle { id: bar; anchors { left: gone.right; right: rest.left; leftMargin: 10; rightMargin: 10; verticalCenter: parent.verticalCenter } height: 5; radius: 2.5; color: Tokens.edge
                        Rectangle { width: parent.width * tune.now / Math.max(1, tune.long); height: 5; radius: 2.5; color: Tokens.gold }
                        MouseArea { anchors { fill: parent; margins: -9 } enabled: t.player?.canSeek ?? false; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: e => along.to((e.x - 9) / bar.width * tune.long) } }
                }
            }
            Row { visible: t.player === null; spacing: 9; bottomPadding: 2; Repeater { model: [["youtube", "YouTube Music"], ["apple", "Apple Music"]]; Hex { required property var modelData; text: modelData[1]; onPressed: { t.open = ""; Niri.spawn(["/usr/lib/astrid/music", "from", modelData[0]]) } } } }
            Label { visible: t.line.stands.length > 0; text: "Messages"
                Text { anchors { right: parent.right; rightMargin: 2; bottom: parent.bottom; bottomMargin: 6 } text: "Put all away"; color: all.containsMouse || activeFocus ? Tokens.ink : Tokens.soft; activeFocusOnTab: true; font { family: Tokens.mono; pixelSize: 12 } function away() { for (const c of t.line.stands) if (!c.more.length || c.key.startsWith("note")) c.shut() } Keys.onReturnPressed: away(); Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: away(); MouseArea { id: all; anchors { fill: parent; margins: -6 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: parent.away() } } }
            Repeater { model: ScriptModel { values: t.line.stands.slice(0, 6).map(c => c.key) } Note { required property string modelData; flat: true; width: parent.width; card: t.line.stands.find(c => c.key === modelData) ?? null; onDone: t.open = "" } }
            // This month
            Item { width: 1; height: 12 }
            Grid {
                id: month
                readonly property int first: new Date(Facts.now.getFullYear(), Facts.now.getMonth(), 1).getDay(); readonly property int days: new Date(Facts.now.getFullYear(), Facts.now.getMonth() + 1, 0).getDate()
                width: parent.width; columns: 7; Accessible.ignored: true
                Repeater {
                    model: 7 + month.first + month.days
                    Rectangle {
                        required property int index; readonly property int day: index - 6 - month.first; readonly property bool today: day === Facts.now.getDate()
                        width: Math.floor(month.width / 7); height: 26; radius: 9; color: today ? Tokens.gold : "transparent"
                        Text { anchors.centerIn: parent; text: parent.index < 7 ? "SMTWTFS"[parent.index] : parent.day > 0 ? parent.day : ""; color: parent.today ? Tokens.on : parent.index < 7 ? Tokens.faint : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } }
                    }
                }
            }
        }
        Icon { visible: t.level; anchors.verticalCenter: parent.verticalCenter; name: /^Bright/.test(Facts.shown) ? "sun" : /^Muted/.test(Facts.shown) ? "muted" : "sound"; tone: Tokens.ink }
        Rectangle { visible: t.level; anchors.verticalCenter: parent.verticalCenter; width: 150; height: 5; radius: 2.5; color: Tokens.edge; Rectangle { width: parent.width * Math.max(0, Math.min(1, t.line.level)); height: 5; radius: 2.5; color: Tokens.gold } }
        Word { visible: t.level; text: Math.round(Math.max(0, t.line.level) * 100); width: 24; horizontalAlignment: Text.AlignRight }
        Rectangle { visible: !t.level && t.line.goes !== ""; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: t.tone }
        Word { visible: !t.level && text !== ""; text: t.line.goes; elide: Text.ElideRight; width: Math.min(implicitWidth, t.away ? 640 : mid.free) }
        Cover { visible: t.plays && !t.level && there; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; radius: 6 }
        Bars { visible: t.plays && !t.level; anchors.verticalCenter: parent.verticalCenter }
        Word { visible: t.plays && !t.level && !t.line.goes; text: t.song; elide: Text.ElideRight; width: Math.min(implicitWidth, 190, mid.free + 21); color: Tokens.soft }
        Word { visible: !t.full && !t.level; text: Facts.time }
        Word { visible: !t.full && !t.level && !t.line.goes && !t.plays; text: Qt.formatDate(Facts.now, "ddd MMM d"); color: Tokens.soft }
        Row { visible: !t.full && !t.level && t.line.stands.length > 0; spacing: 5; Icon { anchors.verticalCenter: parent.verticalCenter; name: "bell"; size: 16; tone: Tokens.gold } Word { text: t.line.stands.length; color: Tokens.gold } }
    }

    // ---- the quick actions
    readonly property var radio: Bluetooth.defaultAdapter; readonly property var heads: (radio?.devices.values ?? []).filter(d => d.connected)
    readonly property bool cable: Facts.net === "Cable"; readonly property var cell: Facts.cell; readonly property real charge: cell?.ready && cell.isPresent ? cell.percentage : -1
    function theme() { Quickshell.execDetached(["/usr/lib/astrid/theme", "toggle"]) }
    readonly property var modes: [PowerProfile.PowerSaver, PowerProfile.Balanced, PowerProfile.Performance]
    Island {
        id: quick
        side: 1; at: t.width - t.edge; y: 10; wide: 372; room: t.height * 0.8; what: "Quick actions"; onPressed: t.turn("right"); open: t.open === "right"
        opacity: t.away ? 0 : 1; panel: Quick { islands: t }
        // Only while they are used or shut: who wants to know sees it without opening anything
        Sign { visible: Facts.watchers.length > 0 || Facts.eye === "off"; name: Facts.eye === "off" ? "nocamera" : "camera"; what: "Camera: " + (Facts.watchers.join(", ") || "off"); tone: Facts.watchers.length ? Tokens.rose : Tokens.faint; onPressed: t.turn("right") }
        Sign { visible: !!Facts.mic?.audio && (Facts.listeners.length > 0 || Facts.muted); name: Facts.muted ? "nomic" : "mic"; what: Facts.muted ? "Microphone off. Turns it on" : "Microphone: " + Facts.listeners.join(", ") + ". Turns it off"; tone: Facts.listeners.length && !Facts.muted ? Tokens.rose : Tokens.faint; onPressed: Facts.mic.audio.muted = !Facts.muted }
        Sign { name: "wifi"; what: "Wi-Fi: " + Facts.network; tone: Facts.net ? Tokens.blue : Tokens.faint; onPressed: t.turn("right") }
        Sign { name: "bluetooth"; what: "Bluetooth: " + (t.radio?.enabled ? "on" : "off"); tone: t.radio?.enabled ? Tokens.cyan : Tokens.faint; onPressed: t.turn("right") }
        Sign { name: "cup"; what: "Stay awake: " + Awake.says; tone: Awake.on ? Tokens.gold : Tokens.faint; onPressed: Awake.keep(Awake.on ? 0 : -1) }
        Sign { name: "gauge"; what: "Performance: " + ["quiet", "balanced", "fast"][t.modes.indexOf(PowerProfiles.profile)]; tone: [Tokens.good, Tokens.violet, Tokens.rose][t.modes.indexOf(PowerProfiles.profile)] ?? Tokens.faint; onPressed: t.turn("right") }
        Sign { name: Tokens.light ? "sun" : "moon"; what: Tokens.light ? "Dark theme" : "Light theme"; tone: Tokens.ink; onPressed: t.theme() }
        Row {
            visible: t.charge >= 0; spacing: 7
            Item { width: 27; height: 34
                Rectangle { y: 11; width: 23; height: 12; radius: 4; color: "transparent"; border { width: 1.5; color: Tokens.soft }
                    Rectangle { x: 3; y: 3; width: Math.max(2, 17 * t.charge); height: 6; radius: 1.6; color: t.charge < 0.15 && !Facts.fills ? Tokens.rose : Tokens.good } }
                Rectangle { x: 24.5; y: 15; width: 1.8; height: 4; radius: 0.9; color: Tokens.soft } }
            Word { text: Math.round(t.charge * 100) + (Facts.fills ? "+" : ""); Accessible.name: Facts.battery }
        }
    }

    // ---- what just came
    Column {
        id: news
        readonly property var list: t.open || (Niri.field?.distance === 2) && !t.line.cards.some(c => c.must) ? [] : t.full ? t.line.cards.filter(c => c.must) : t.line.cards.slice(0, 4)
        width: 400; x: Math.round((t.width - width) / 2); y: mid.opacity ? 54 : 12; spacing: 8
        Binding { target: t.line; property: "near"; value: over.hovered } Binding { target: Notes; property: "near"; value: over.hovered }
        HoverHandler { id: over }
        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 180 } NumberAnimation { property: "y"; from: -20; duration: 320; easing { type: Easing.BezierSpline; bezierCurve: Tokens.glide } } }
        move: Transition { NumberAnimation { property: "y"; duration: 220; easing.type: Easing.OutCubic } }
        Repeater { id: notes; model: ScriptModel { values: (news.list ?? []).map(c => c.key) } Note { required property string modelData; width: 400; card: news.list.find(c => c.key === modelData) ?? card } }
        function shut(c) { t.line.puts(c) }
    }
}
