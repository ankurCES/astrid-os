import QtQuick

// Four corners: something that is being watched.
Item {
    id: c; property color tint: root.edge; property real arm: 14; property real thick: 1.2
    Repeater { model: 4; Item { required property int index; x: index % 2 ? c.width : 0; y: index > 1 ? c.height : 0; Rectangle { x: index % 2 ? -c.arm : 0; y: index > 1 ? -c.thick : 0; width: c.arm; height: c.thick; color: c.tint } Rectangle { x: index % 2 ? -c.thick : 0; y: index > 1 ? -c.arm : 0; width: c.thick; height: c.arm; color: c.tint } } }
}
