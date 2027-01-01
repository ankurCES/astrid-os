import QtQuick
import QtQuick.Shapes
import Quickshell.Services.UPower

// The face of the lock and of the sign-in. Nothing here comes from outside this folder: one import that fails, and nothing locks
Rectangle {
    id: d
    property bool signIn: false                        // asks for the name too, and can restart
    property alias name: who.text
    property string said; property bool busy: false    // busy: the password is being checked
    property string used                               // "Microphone on", while something listens or watches
    property string waits                              // what hangs on this password, in no color: nothing is wrong
    signal entered(string name, string password); signal typing(); signal power(string what)
    property date now: new Date(); property var caps   // caps: nobody knows until the first letter
    readonly property var cell: UPower.displayDevice
    // a timer in Qt may be 5% late, 3 s in a minute: so a long wait stops short of the full minute, and a short one does the rest
    function tick() { now = new Date(); const left = 60000 - now % 60000; beat.interval = left > 4000 ? left - 3200 : left; beat.restart() }
    function take() { if (!signIn || name) pass.forceActiveFocus(); else who.forceActiveFocus() }
    color: "#070709"; Component.onCompleted: { tick(); take() }
    Timer { id: beat; onTriggered: d.tick() }

    component Say: Text { textFormat: Text.PlainText; color: "#9b9aa3"; font { family: "Schibsted Grotesk"; pixelSize: 15 } }
    component Hair: Rectangle { height: 1; color: "#26262f" }
    component Field: TextInput {
        id: f
        property string hint
        width: 320; height: 42; verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true; activeFocusOnTab: true
        color: "#f2f1ee"; selectionColor: "#d8b56a"; selectedTextColor: "#111111"; font { family: "Schibsted Grotesk"; pixelSize: 18; letterSpacing: echoMode === TextInput.Password ? 5 : 0 }
        cursorDelegate: Rectangle { width: 1; color: "#f2f1ee"; visible: f.activeFocus && f.text }    // stands still, so that the panel can rest
        Accessible.name: hint
        Say { visible: !f.text; anchors.verticalCenter: parent.verticalCenter; text: f.hint; color: "#55545e"; font.pixelSize: 18 }
        Hair { anchors.bottom: parent.bottom; width: parent.width; color: f.activeFocus ? "#d8b56a" : "#26262f" }
    }
    component Press: Item {
        id: h
        property string text; signal pressed()
        readonly property bool hot: area.containsMouse || activeFocus
        implicitWidth: said.implicitWidth + 32; implicitHeight: 33; activeFocusOnTab: true
        Keys.onReturnPressed: pressed(); Keys.onEnterPressed: pressed(); Keys.onSpacePressed: pressed()
        Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeWidth: -1; fillColor: h.hot ? "#d8b56a" : "#1a1a21"; startX: 9; startY: 0
                PathLine { x: h.width - 9; y: 0 } PathLine { x: h.width; y: h.height / 2 } PathLine { x: h.width - 9; y: h.height }
                PathLine { x: 9; y: h.height } PathLine { x: 0; y: h.height / 2 } PathLine { x: 9; y: 0 }
            }
        }
        Say { id: said; anchors.centerIn: parent; text: h.text; color: h.hot ? "#111111" : "#f2f1ee"; font.pixelSize: 14 }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
    }

    MouseArea { anchors.fill: parent; onPressed: d.take() }

    Say { id: time; anchors.horizontalCenter: parent.horizontalCenter; y: d.height * 0.21; text: d.now.toLocaleTimeString(Qt.locale("en_US"), "h:mm AP").slice(0, -3); color: "#f2f1ee"; font { pixelSize: d.height * 0.17; features: ({ "case": 1 }) } renderTypeQuality: Text.VeryHighRenderTypeQuality }        // so large, the curves have corners without it
    Say { id: day; anchors { horizontalCenter: parent.horizontalCenter; top: time.bottom } text: d.now.toLocaleDateString(Qt.locale("en_US"), "dddd, MMMM d"); font.pixelSize: 21 }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter; y: d.height * 0.6; spacing: 14
        Field { id: who; visible: d.signIn; hint: "Name"; maximumLength: 64; onAccepted: pass.forceActiveFocus(); onTextEdited: d.typing() }
        Field {
            id: pass
            hint: d.busy ? "Checking" : "Password"; Accessible.passwordEdit: true; echoMode: TextInput.Password; passwordCharacter: "◆"; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText; maximumLength: 500
            onAccepted: if (d.signIn && !d.name.trim()) who.forceActiveFocus(); else if (text && !d.busy) { const p = text; clear(); d.entered(d.name.trim(), p) }
            onTextEdited: d.typing()
            // Qt does not tell about Caps Lock. A letter does: big without Shift, or small with it
            Keys.onPressed: e => {
                if (e.key === Qt.Key_CapsLock && d.caps !== undefined) d.caps = !d.caps
                else if (e.key === Qt.Key_Escape) clear()
                else if (e.text.length === 1 && e.text.toLowerCase() !== e.text.toUpperCase()) d.caps = (e.text === e.text.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
            }
        }
        Say { width: 320; height: 40; wrapMode: Text.Wrap; text: [d.said, d.waits, d.caps ? "Caps Lock is on" : ""].filter(s => s).join(". "); color: d.said ? "#f07a9a" : "#9b9aa3"; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
    }

    // The closed Line: after signing in it stands in the same place
    Item {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 22 }
        width: Math.min(744, d.width - (d.signIn ? 460 : 64)); height: 36
        Hair { width: (parent.width - 76) / 2; y: 17 }
        Hair { anchors.right: parent.right; width: Math.max(0, (parent.width - 76) / 2 - (used.visible ? used.width + 16 : 0)); y: 17 }
        Say { id: used; visible: d.used !== ""; x: parent.width / 2 + 38; width: Math.min(implicitWidth, 640, d.width / 2 - (d.signIn ? 272 : 86)); anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: d.used; font.pixelSize: 14 }
        Shape {
            anchors.centerIn: parent; width: 44; height: 20; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeColor: "#c9c8cf"; strokeWidth: 2.6; fillColor: "transparent"; PathAngleArc { centerX: 11; centerY: 10; radiusX: 7.5; radiusY: 7.5; sweepAngle: 360 } }
            ShapePath { strokeColor: d.used && !/^(Nobody gets in$|Left open for )/.test(d.used) ? "#d8b56a" : "#74737e"; strokeWidth: 2.6; fillColor: "transparent"; joinStyle: ShapePath.MiterJoin; PathSvg { path: "M27 2.8h11l4.2 7.2-4.2 7.2H27L22.8 10z" } }
            ShapePath { strokeWidth: -1; fillColor: "#d8b56a"; PathSvg { path: "M20 5.5 24.5 10 20 14.5 15.5 10z" } }
        }
    }
    Say { anchors { left: parent.left; leftMargin: 28; bottom: parent.bottom; bottomMargin: 31 } visible: d.cell.ready && d.cell.isLaptopBattery && d.cell.percentage < 0.15; text: "Battery " + Math.round(d.cell.percentage * 100) + "%" + (UPower.onBattery ? "" : ", charging") }
    Row {
        visible: d.signIn; spacing: 10; anchors { right: parent.right; rightMargin: 28; bottom: parent.bottom; bottomMargin: 23.5 }
        Press { text: "Restart"; onPressed: d.power("reboot") }
        Press { text: "Shut down"; onPressed: d.power("poweroff") }
    }
}
