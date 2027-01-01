import QtQuick
import QtQuick.Effects

// A small thing that floats at the top and opens into a large one: the same piece of the screen grows, and what was in it fades away
FocusScope {
    id: i
    default property alias content: row.data
    property bool open: false; property Component panel; property real wide: 372; property int side: 0      // -1 stands still at its left edge, 1 at the right one, 0 in the middle
    property real room: 800; property string what; readonly property alias body: inside.item; readonly property alias hot: over.hovered
    signal pressed()
    property real at: 0      // the edge, or the middle, that stands still
    readonly property real goal: open ? wide : Math.ceil(row.width) + 30
    x: Math.round(side < 0 ? at : side > 0 ? at - width : at - width / 2); width: goal; height: open ? Math.min(room, (inside.item?.implicitHeight ?? 0) + 28) : 36; visible: opacity > 0; z: height > 40 ? 1 : 0
    component Grow: Behavior { NumberAnimation { duration: 260; easing { type: Easing.BezierSpline; bezierCurve: Tokens.glide } } }
    Grow on width { } Grow on height { }
    Behavior on opacity { NumberAnimation { duration: 160 } }
    Accessible.role: Accessible.Button; Accessible.name: what; Accessible.onPressAction: pressed()
    RectangularShadow { anchors.fill: ground; radius: ground.radius; blur: i.open ? 44 : 22; offset.y: i.open ? 14 : 5; color: Tokens.shadow }
    Rectangle { id: ground; anchors.fill: parent; radius: i.open ? 24 : 18; color: Tokens.line; border { width: 1; color: i.hot && !i.open ? Tokens.faint : Tokens.edge } Behavior on radius { NumberAnimation { duration: 200 } } }
    HoverHandler { id: over }
    MouseArea { anchors.fill: parent; cursorShape: i.open ? Qt.ArrowCursor : Qt.PointingHandCursor; onClicked: if (!i.open) i.pressed() }
    Item {
        anchors { fill: parent; margins: 1 } clip: true
        Row { id: row; x: 14; height: 34; spacing: 13; opacity: i.open ? 0 : 1; visible: opacity > 0; Behavior on opacity { NumberAnimation { duration: 90 } } }
        // Loaded when it opens, kept until it is small again
        Loader { id: inside; x: 13; y: 13; width: i.wide - 28; focus: true; active: i.open || i.height > 40; sourceComponent: i.panel; opacity: i.open ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 170 } } }
    }
}
