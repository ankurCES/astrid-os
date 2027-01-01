import QtQuick

// One row: what it is on the left, what it does or how it stands on the right
Rectangle {
    id: r
    property string text; property string note; property bool chosen: false; property color noteColor: Tokens.soft
    signal pressed(); signal hovered()
    implicitHeight: 38.5; radius: Tokens.row; color: chosen || area.containsMouse ? Tokens.raise : "transparent"
    Accessible.role: Accessible.ListItem; Accessible.name: text + (note ? ", " + note : ""); Accessible.onPressAction: pressed()
    Text { id: right; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, r.width * 0.5); elide: Text.ElideRight; text: r.note; textFormat: Text.PlainText; color: r.noteColor; font { family: Tokens.mono; pixelSize: 13 } }
    Text { anchors { left: parent.left; leftMargin: 10; right: right.left; rightMargin: 16; verticalCenter: parent.verticalCenter } elide: Text.ElideRight; text: r.text; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.face; pixelSize: 15 } }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPositionChanged: r.hovered(); onClicked: r.pressed() }
}
