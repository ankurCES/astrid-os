import QtQuick
import Quickshell

// One line to type in
Item {
    id: e
    property alias text: line.text; property alias input: line; property string hint; property bool secret: false; property var files: null        // files: who takes copied files, so that their names are not typed here
    signal done()
    readonly property bool far: QsWindow.window?.keyless ?? false; readonly property bool here: line.activeFocus && !far      // far: a voice opened the Line, and what is typed goes to the program below
    implicitWidth: 320; implicitHeight: 34
    function take() { line.forceActiveFocus() }
    TextInput {
        id: line
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
        color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: "#111111"; selectByMouse: true; clip: true; activeFocusOnTab: true
        font { family: Tokens.face; pixelSize: 15 }
        echoMode: e.secret ? TextInput.Password : TextInput.Normal; inputMethodHints: e.secret ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText : Qt.ImhNone
        cursorDelegate: Rectangle { width: 1; color: Tokens.ink; visible: e.here }  // Qt's own blinks and draws all the time
        Keys.onPressed: k => { const m = k.modifiers, takes = !!e.files && m & Qt.ControlModifier && k.key === Qt.Key_V && /^file:\/\//.test(Quickshell.clipboardText); k.accepted = takes || k.text >= " " && (m & Qt.MetaModifier || m & Qt.AltModifier && !(m & Qt.ControlModifier)); if (takes) e.files(Quickshell.clipboardText) }        // Super+C is no letter
        onAccepted: e.done(); Accessible.name: e.hint
        Text { visible: !line.text; text: e.far ? "Super+Space to type" : e.hint; textFormat: Text.PlainText; color: Tokens.faint; font: line.font }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 / (QsWindow.window?.devicePixelRatio ?? 1); color: e.here ? Tokens.gold : Tokens.edge }
}
