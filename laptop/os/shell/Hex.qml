import QtQuick
import QtQuick.Shapes

// Things you press
Item {
    id: h
    property string text; property bool lit: false
    readonly property bool hot: area.containsMouse || activeFocus
    signal pressed()
    implicitWidth: said.implicitWidth + 32; implicitHeight: 33
    activeFocusOnTab: enabled; opacity: enabled ? 1 : 0.4
    // a key that is held presses once, not again and again
    Keys.onReturnPressed: e => key(e); Keys.onEnterPressed: e => key(e); Keys.onSpacePressed: e => key(e)
    function key(e) { if (!e.isAutoRepeat) pressed() }
    Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
    Shape {
        anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeWidth: -1; fillColor: h.hot ? Tokens.gold : Tokens.raise; startX: 9; startY: 0
            PathLine { x: h.width - 9; y: 0 } PathLine { x: h.width; y: h.height / 2 } PathLine { x: h.width - 9; y: h.height }
            PathLine { x: 9; y: h.height } PathLine { x: 0; y: h.height / 2 } PathLine { x: 9; y: 0 }
        }
    }
    Text { id: said; anchors.centerIn: parent; text: h.text; textFormat: Text.PlainText; color: h.hot ? "#111111" : h.lit ? Tokens.gold : Tokens.ink; font { family: Tokens.face; pixelSize: 14 } }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
}
