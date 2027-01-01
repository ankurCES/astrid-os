import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import Quickshell.Services.UPower
import "hits.js" as H

// The quick actions, open. What has more to it than on and off opens its card in the Line
Column {
    id: q
    property var islands
    width: parent?.width ?? 0
    // A press on the sign switches it, one beside it shows what there is to choose
    component Tile: Rectangle {
        id: i
        property string name; property string what; property string says; property bool on: false; property color tone; signal turned(); signal opened()
        width: (q.width - 9) / 2; height: 58; radius: Tokens.round; color: Tokens.raise; activeFocusOnTab: true; border { width: activeFocus ? 2 : 0; color: Tokens.gold }
        Accessible.role: Accessible.Button; Accessible.name: what + ": " + says; Accessible.onPressAction: turned(); Keys.onSpacePressed: e => { if (!e.isAutoRepeat) turned() } Keys.onReturnPressed: e => { if (!e.isAutoRepeat) opened() }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: i.opened() }
        Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; radius: 18; color: i.on ? i.tone : Tokens.edge; Icon { anchors.centerIn: parent; name: i.name; tone: i.on ? Tokens.on : Tokens.soft } MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: i.turned() } }
        Column { x: 56; anchors.verticalCenter: parent.verticalCenter; width: i.width - 64
            Text { text: i.what; color: Tokens.ink; font { family: Tokens.face; pixelSize: 14; weight: Font.Medium } }
            Text { width: parent.width; elide: Text.ElideRight; text: i.says; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } } }
    }
    function card(name) { islands.open = ""; islands.line.openCard(name) }
    readonly property var radio: islands.radio
    Row {
        spacing: 9
        Tile { focus: true; name: "wifi"; what: "Wi-Fi"; tone: Tokens.blue; on: Networking.wifiEnabled; says: !on ? "Off" : islands.cable ? "On" : Facts.net || "Not connected"; onTurned: Networking.wifiEnabled = !Networking.wifiEnabled; onOpened: q.card("wifi") }
        Tile { name: "bluetooth"; what: "Bluetooth"; tone: Tokens.cyan; on: !!q.radio?.enabled; says: !q.radio ? "None here" : !on ? "Off" : H.flat(islands.heads[0]?.name) || "On"; onTurned: if (q.radio) q.radio.enabled = !q.radio.enabled; onOpened: q.card("bluetooth") }
    }
    Item { width: 1; height: 9; visible: eyes.visible }
    Row {
        id: eyes
        spacing: 9; visible: Facts.eye !== "" || !!Facts.mic?.audio
        Tile { visible: Facts.eye !== ""; name: on ? "camera" : "nocamera"; what: "Camera"; tone: Facts.watchers.length ? Tokens.rose : Tokens.good; on: Facts.eye === "on"; says: !on ? "Off" : Facts.watchers.join(", ") || "Not in use"; onTurned: Facts.look(!on); onOpened: q.card("camera") }
        Tile { visible: !!Facts.mic?.audio; name: on ? "mic" : "nomic"; what: "Microphone"; tone: Facts.listeners.length ? Tokens.rose : Tokens.good; on: !Facts.muted; says: !on ? "Off" : Facts.listeners.join(", ") || "Not in use"; onTurned: Facts.mic.audio.muted = on; onOpened: q.card("sound") }
    }
    component Label: Item { property string text; property string note; width: q.width; height: 36; Text { x: 2; anchors { bottom: parent.bottom; bottomMargin: 6 } text: parent.text; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } } Text { anchors { right: parent.right; rightMargin: 2; bottom: parent.bottom; bottomMargin: 6 } text: parent.note; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } } }
    Label { text: "Theme" }
    Seg { width: q.width; what: "Theme"; list: ["Dark", "Light"]; at: Tokens.light ? 1 : 0; onChosen: i => Quickshell.execDetached(["/usr/lib/astrid/theme", i ? "light" : "dark"]) }
    Item { width: 1; height: 8 }
    Seg { width: q.width; what: "Glass"; list: ["Solid", "Glass"]; at: Tokens.glass ? 1 : 0; onChosen: i => Quickshell.execDetached(["/usr/lib/astrid/theme", "glass", i ? "on" : "off"]) }
    Label { text: "Wallpaper"; note: Facts.wall.on ? Facts.wall.name : "" }
    Seg { width: q.width; what: "Wallpaper"; list: ["Another", "Keep this", "Off"]; at: !Facts.wall.on ? 2 : Facts.wall.stays ? 1 : 0; onChosen: i => Facts.hang(["next", "keep", "off"][i]) }
    Label { text: "Stay awake"; note: Awake.on ? Awake.says : "" }
    Seg { width: q.width; what: "Stay awake"; readonly property var all: [0, 1, 3, -1]; list: ["Off", "1 hour", "3 hours", "Always"]; at: all.indexOf(Awake.hours); onChosen: i => Awake.keep(all[i]) }
    Label { text: "Performance" }
    Seg { width: q.width; what: "Performance"; list: PowerProfiles.hasPerformanceProfile ? ["Quiet", "Balanced", "Fast"] : ["Quiet", "Balanced"]; at: islands.modes.indexOf(PowerProfiles.profile); onChosen: i => PowerProfiles.profile = islands.modes[i] }
    Item { width: 1; height: 12 }
    Amount { width: q.width; visible: !!Facts.sound; sign: off ? "muted" : "sound"; what: "Volume"; value: Facts.sound?.volume ?? 0; off: !!Facts.sound?.muted; onMoved: to => { if (to > value) Facts.sound.muted = false; Facts.sound.volume = to } onPressed: Facts.sound.muted = !Facts.sound.muted }
    Amount {
        id: lamp
        property real next: -1; width: q.width; visible: value > 0; sign: "sun"; what: "Brightness"; least: 0.01; onMoved: to => { value = next = to; if (!dim.running) dim.go() }
        Process { running: true; command: ["/usr/lib/astrid/light", "get"]; stdout: StdioCollector { onStreamFinished: lamp.value = Math.max(0, parseInt(text) / 100 || 0) } }
        Process { id: dim; onExited: if (lamp.next >= 0) go(); function go() { const n = Math.round(lamp.next * 100); lamp.next = -1; exec(["/usr/lib/astrid/light", n + "%"]) } }      // one at a time, the last one counts
    }
    // How the computer is. Read only while somebody looks; the large graphics chip is not woken for it
    Process {
        running: true; stdout: SplitParser { onRead: l => q.reads(l.split(" ")) }
        command: ["sh", "-c", 'for h in /sys/class/hwmon/hwmon*; do case $(cat $h/name) in coretemp|k10temp|cpu_thermal) t=$h/temp1_input;; esac; done; for d in /sys/bus/pci/devices/*; do read v < $d/vendor; read k < $d/class; case $v$k in 0x10de0x03*) g=$d/power/runtime_status;; esac; done; while :; do read x a b c i w r < /proc/stat; set -- $r; echo $((a+b+c+${1:-0}+${2:-0})) $((i+w)) $(($(cat ${t:-/dev/null})+0)) $(awk \'/^MemTotal/{t=$2}/^MemAvail/{print t-$2, t}\' /proc/meminfo) $(cat ${g:-/dev/null}); sleep 1.5; done']
    }
    property var was: null; property string cpu: "–"; property string memory: "–"; property string chip: ""
    function reads(w) { const [on, off, heat, used, all] = w.map(Number); if (was) { const d = on - was[0], all_ = d + off - was[1]; cpu = (all_ > 0 ? Math.round(d / all_ * 100) : 0) + "%" + (heat ? " " + Math.round(heat / 1000) + "°" : "") } was = [on, off]; memory = (used / 1048576).toFixed(1) + " of " + Math.round(all / 1048576) + " GB"; chip = w[5] ?? "" }
    component Reading: Item { property string name; property string says; width: (q.width - 24) / 2; height: 22; Text { text: parent.name; color: Tokens.faint; font { family: Tokens.mono; pixelSize: 12 } } Text { anchors.right: parent.right; text: parent.says; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 12 } } }
    Item { width: 1; height: 12 }
    Flow {
        x: 2; width: q.width - 2; spacing: 0; readonly property real gap: 20
        Reading { name: "cpu"; says: q.cpu } Item { width: 20; height: 1 } Reading { name: "mem"; says: q.memory }
        Reading { visible: q.chip !== ""; name: "gpu"; says: q.chip === "active" ? "awake" : "asleep" } Item { visible: q.chip !== ""; width: 20; height: 1 }
        Reading { visible: islands.charge >= 0; name: "bat"; says: { const c = islands.cell, s = Facts.fills ? c.timeToFull : c?.timeToEmpty ?? 0, m = Math.round(s / 60); return Math.round(islands.charge * 100) + "%" + (m > 0 && m < 6000 ? " " + (m > 59 ? Math.floor(m / 60) + "h " : "") + m % 60 + "m" : "") } }
    }
    Text { topPadding: 8; x: 2; text: "Battery and power"; color: more.containsMouse || activeFocus ? Tokens.ink : Tokens.soft; activeFocusOnTab: true; font { family: Tokens.mono; pixelSize: 12 } Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: q.card("power"); Keys.onReturnPressed: q.card("power"); MouseArea { id: more; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: q.card("power") } }
}
