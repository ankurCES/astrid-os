import QtQuick
import QtQuick.Shapes

// Things you press.
Item {
    id: h; property string text: ""; property bool lit: false; property real k: 1; readonly property real c: 11 * k; signal pressed(); implicitWidth: said.implicitWidth + 36 * root.u * k; implicitHeight: 34 * root.u * k; activeFocusOnTab: true; Keys.onReturnPressed: pressed(); Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
    Shape { anchors.fill: parent; preferredRendererType: Shape.CurveRenderer; ShapePath { strokeColor: h.activeFocus || area.containsMouse ? root.paper : h.lit ? root.mist : root.edge; strokeWidth: 1; fillColor: h.lit ? "#26292f" : "#cc0c0d10"; startX: h.c; startY: 0.5; PathLine { x: h.width - h.c; y: 0.5 } PathLine { x: h.width - 0.5; y: h.height / 2 } PathLine { x: h.width - h.c; y: h.height - 0.5 } PathLine { x: h.c; y: h.height - 0.5 } PathLine { x: 0.5; y: h.height / 2 } PathLine { x: h.c; y: 0.5 } } }
    Text { id: said; textFormat: Text.PlainText; anchors.centerIn: parent; text: h.text; color: h.lit ? root.paper : root.mist; font.family: root.face; font.pixelSize: 13 * root.u * k } MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
}
