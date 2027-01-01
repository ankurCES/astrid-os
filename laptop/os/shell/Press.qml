import QtQuick

// A sign that one presses, with room around it
Rectangle {
    id: p
    property string name; property string what; property color tone: Tokens.ink; signal pressed()
    width: 32; height: 32; radius: Tokens.row; color: area.containsMouse && enabled ? Tokens.edge : "transparent"; opacity: enabled ? 1 : 0.35; activeFocusOnTab: enabled; border { width: activeFocus ? 2 : 0; color: Tokens.gold }
    Accessible.role: Accessible.Button; Accessible.name: what; Accessible.onPressAction: pressed(); Keys.onReturnPressed: e => { if (!e.isAutoRepeat) pressed() } Keys.onSpacePressed: e => { if (!e.isAutoRepeat) pressed() }
    Icon { anchors.centerIn: parent; name: p.name; tone: p.tone }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: p.pressed() }
}
