import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Io
import Quickshell.Services.UPower

// The face of the lock and of the sign-in. Nothing here comes from outside this folder: one import that fails, and nothing locks
Rectangle {
    id: d
    property bool signIn: false                        // asks for the name too, and can restart
    property alias name: who.text
    property string said; property bool busy: false    // busy: the password is being checked
    property string used                               // "Microphone on", while something listens or watches
    property string sees; property bool face: false    // what the infrared camera says; whether it knows somebody here
    property string waits                              // what hangs on this password, in no color: nothing is wrong
    property var art: null; property bool awake: true; property bool safe: true  // art: what hangs behind the windows, as `wallpaper draw` says it. awake: somebody may be looking. safe: what comes from another folder may come now
    signal entered(string name, string password); signal typing(); signal looked(); signal power(string what)
    property date now: new Date(); property var caps   // caps: nobody knows until the first letter
    readonly property var cell: UPower.displayDevice
    // a timer in Qt may be 5% late, 3 s in a minute: so a long wait stops short of the full minute, and a short one does the rest
    function tick() { now = new Date(); const left = 60000 - now % 60000; beat.interval = left > 4000 ? left - 3200 : left; beat.restart() }
    function take() { awake = true; rest.restart(); if (!signIn || name) pass.forceActiveFocus(); else who.forceActiveFocus() }
    color: c.ground; Component.onCompleted: { tick(); take() }
    Timer { id: beat; onTriggered: d.tick() }

    // The colors of shell/Tokens.qml, as far as they are needed here. theme: the file with the word for it, "light", "light glass", or anything else
    property string theme; readonly property string look: Quickshell.env("ASTRID_THEME") || word.text().trim(); readonly property bool light: /^light( glass)?$/.test(look); readonly property bool glass: / glass$/.test(look)
    FileView { id: word; path: d.theme; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }
    readonly property var full: light ? { ground: "#e6e9ef", line: "#ffffff", raise: "#eceff5", edge: "#d0d5df", ink: "#171a21", soft: "#545c6c", faint: "#7c8495", on: "#ffffff", gold: "#8a6109", rose: "#c02f5a" }
        : { ground: "#0b0c10", line: "#171a21", raise: "#20242e", edge: "#2b303c", ink: "#e7e9ef", soft: "#9ba2b3", faint: "#6b7282", on: "#0b0c10", gold: "#e2bd6c", rose: "#f27c9c" }
    readonly property var c: glass ? Object.assign({}, full, light ? { line: "#c7ffffff", edge: "#4d1c2438", soft: "#454d5d" } : { line: "#c72f333b", edge: "#40ffffff", soft: "#c4c9d4" }) : full

    component Say: Text { textFormat: Text.PlainText; color: d.c.soft; font { family: "Schibsted Grotesk"; pixelSize: 15 } }
    component Field: TextInput {
        id: f
        property string hint
        width: 320; height: 44; leftPadding: 16; rightPadding: 16; verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true; activeFocusOnTab: true
        color: d.c.ink; selectionColor: d.c.gold; selectedTextColor: d.c.on; font { family: "Schibsted Grotesk"; pixelSize: 17; letterSpacing: echoMode === TextInput.Password ? 5 : 0 }
        cursorDelegate: Rectangle { width: 1; color: d.c.ink; visible: f.activeFocus && f.text }    // stands still, so that the panel can rest
        Accessible.name: hint
        Rectangle { z: -1; anchors.fill: parent; radius: 14; color: d.c.line; border { width: f.activeFocus ? 2 : 1; color: f.activeFocus ? d.c.gold : d.c.edge } }
        Say { visible: !f.text; x: 16; anchors.verticalCenter: parent.verticalCenter; text: f.hint; font.pixelSize: 17 }
    }
    component Press: Rectangle {
        id: h
        property string text; signal pressed()
        implicitWidth: said.implicitWidth + 32; implicitHeight: 33; radius: 10; color: d.c.line; activeFocusOnTab: true
        border { width: activeFocus ? 2 : 1; color: activeFocus ? d.c.gold : area.containsMouse ? d.c.faint : d.c.edge }
        Keys.onReturnPressed: pressed(); Keys.onEnterPressed: pressed(); Keys.onSpacePressed: pressed()
        Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
        Say { id: said; anchors.centerIn: parent; text: h.text; color: d.c.ink; font.pixelSize: 14 }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
    }

    // The light of the glass, and the thing in front of it. Both are loaded only when everything else stands, from a path and not as an import, and where it does not work there is the plain ground. It moves for two minutes after the last touch
    Loader { anchors.fill: parent; asynchronous: true; source: d.glass && d.safe ? "file://" + Quickshell.shellPath("../wallpaper/Glow.qml") : ""; onLoaded: { item.thing = Qt.binding(() => d.art); item.day = Qt.binding(() => d.light) } }
    Loader { id: behind; anchors.fill: parent; asynchronous: true; opacity: .5; onLoaded: { item.thing = Qt.binding(() => d.art); item.day = Qt.binding(() => d.light); item.there = 0 } }
    onArtChanged: if (art) behind.source = "file://" + Quickshell.shellPath("../wallpaper/Living.qml"); else behind.source = ""
    Timer { interval: 83; repeat: true; running: d.awake && !!behind.item; onTriggered: { behind.item.t += .083; if (behind.item.there < 1) behind.item.there = Math.min(1, behind.item.there + .04) } }
    Timer { id: rest; interval: 120000; onTriggered: d.awake = false }

    MouseArea { anchors.fill: parent; onPressed: d.take() }

    Say { id: time; anchors.horizontalCenter: parent.horizontalCenter; y: d.height * 0.21; text: d.now.toLocaleTimeString(Qt.locale("en_US"), "h:mm AP").slice(0, -3); color: d.c.ink; font { pixelSize: d.height * 0.17; features: ({ "case": 1 }) } renderTypeQuality: Text.VeryHighRenderTypeQuality }        // so large, the curves have corners without it
    Say { id: day; anchors { horizontalCenter: parent.horizontalCenter; top: time.bottom } text: d.now.toLocaleDateString(Qt.locale("en_US"), "dddd, MMMM d"); color: d.art ? d.c.ink : d.c.soft; font.pixelSize: 21 }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter; y: d.height * 0.6; spacing: 14
        Field { id: who; visible: d.signIn; hint: "Name"; maximumLength: 64; onAccepted: pass.forceActiveFocus(); onTextEdited: d.typing() }
        Field {
            id: pass
            hint: d.busy ? "Checking" : d.face ? "Password, or Enter to look" : "Password"; Accessible.passwordEdit: true; echoMode: TextInput.Password; passwordCharacter: "◆"; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText; maximumLength: 500
            onAccepted: if (d.signIn && !d.name.trim()) who.forceActiveFocus(); else if (text && !d.busy) { const p = text; clear(); d.entered(d.name.trim(), p) } else if (d.face) d.looked()
            onTextEdited: { d.typing(); d.awake = true; rest.restart() }
            // Qt does not tell about Caps Lock. A letter does: big without Shift, or small with it
            Keys.onPressed: e => {
                if (e.key === Qt.Key_CapsLock && d.caps !== undefined) d.caps = !d.caps
                else if (e.key === Qt.Key_Escape) clear()
                else if (e.text.length === 1 && e.text.toLowerCase() !== e.text.toUpperCase()) d.caps = (e.text === e.text.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
            }
        }
        Say { width: 320; height: 40; wrapMode: Text.Wrap; text: [d.said, d.sees, d.waits, d.caps ? "Caps Lock is on" : ""].filter(s => s).join(". "); color: d.said ? d.c.rose : d.art ? d.c.ink : d.c.soft; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
    }

    // As Astrid's island on the desktop: after signing in it stands in the same place
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter; y: 10; width: island.width + 30; height: 36; radius: 18; color: d.c.line; border { width: 1; color: d.c.edge }
        Row {
            id: island; x: 15; height: parent.height; spacing: 13
            Shape {
                anchors.verticalCenter: parent.verticalCenter; width: 44; height: 20; preferredRendererType: Shape.CurveRenderer
                ShapePath { strokeColor: d.c.ink; strokeWidth: 2.6; fillColor: "transparent"; PathAngleArc { centerX: 11; centerY: 10; radiusX: 7.5; radiusY: 7.5; sweepAngle: 360 } }
                ShapePath { strokeColor: d.used && !/^(Nobody gets in$|Left open for )/.test(d.used) ? d.c.gold : d.c.faint; strokeWidth: 2.6; fillColor: "transparent"; joinStyle: ShapePath.MiterJoin; PathSvg { path: "M27 2.8h11l4.2 7.2-4.2 7.2H27L22.8 10z" } }
                ShapePath { strokeWidth: -1; fillColor: d.c.gold; PathSvg { path: "M20 5.5 24.5 10 20 14.5 15.5 10z" } }
            }
            Say { visible: d.used !== ""; width: Math.min(implicitWidth, d.width - 160); height: parent.height; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: d.used; color: d.c.ink; font { family: "JetBrains Mono"; pixelSize: 13 } }
        }
    }
    Say { anchors { left: parent.left; leftMargin: 28; bottom: parent.bottom; bottomMargin: 31 } visible: d.cell.ready && d.cell.isLaptopBattery && d.cell.percentage < 0.15; text: "Battery " + Math.round(d.cell.percentage * 100) + "%" + (UPower.onBattery ? "" : ", charging"); font { family: "JetBrains Mono"; pixelSize: 13 } }
    Row {
        visible: d.signIn; spacing: 10; anchors { right: parent.right; rightMargin: 28; bottom: parent.bottom; bottomMargin: 23.5 }
        Press { text: "Restart"; onPressed: d.power("reboot") }
        Press { text: "Shut down"; onPressed: d.power("poweroff") }
    }
}
