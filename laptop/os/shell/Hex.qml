import QtQuick

// Things you press. `lit`: the one that is meant now
Rectangle {
    id: h
    property string text; property bool lit: false
    signal pressed()
    implicitWidth: said.implicitWidth + 32; implicitHeight: 33; radius: Tokens.row; color: lit && enabled ? Tokens.gold : Tokens.raise
    border { width: activeFocus ? 2 : area.containsMouse ? 1 : 0; color: !activeFocus ? Tokens.faint : lit ? Tokens.ink : Tokens.gold }
    activeFocusOnTab: enabled; opacity: enabled ? 1 : 0.4
    // a key that is held presses once, not again and again
    Keys.onReturnPressed: e => key(e); Keys.onEnterPressed: e => key(e); Keys.onSpacePressed: e => key(e)
    function key(e) { if (!e.isAutoRepeat) pressed() }
    Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
    Text { id: said; anchors.centerIn: parent; text: h.text; textFormat: Text.PlainText; color: h.lit && h.enabled ? Tokens.on : Tokens.ink; font { family: Tokens.face; pixelSize: 14 } }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
}
