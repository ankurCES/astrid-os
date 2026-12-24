import QtQuick

// One line to type in.
Item {
    id: entry; property alias text: line.text; property string hint: ""; property bool secret: false; signal done(); implicitWidth: 320 * root.u; implicitHeight: 40 * root.u
    TextInput { id: line; anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter } color: root.paper; font.family: root.face; font.pixelSize: 17 * root.u; selectByMouse: true; clip: true; focus: true; activeFocusOnTab: true; echoMode: entry.secret ? TextInput.Password : TextInput.Normal; inputMethodHints: entry.secret ? Qt.ImhSensitiveData : Qt.ImhNone; Keys.onReturnPressed: entry.done(); Accessible.name: entry.hint
        Text { visible: !line.text; text: entry.hint; color: root.edge; font: line.font } }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: line.activeFocus ? root.mist : root.edge }
}
