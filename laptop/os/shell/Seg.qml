import QtQuick

// One of a few: Left and Right, or a press
Rectangle {
    id: s
    property var list: []; property int at: 0; property string what; signal chosen(i: int)
    implicitHeight: 34; radius: 11; color: Tokens.raise; activeFocusOnTab: true; border { width: activeFocus ? 1 : 0; color: Tokens.blue }
    Keys.onLeftPressed: if (at > 0) chosen(at - 1); Keys.onRightPressed: if (at < list.length - 1) chosen(at + 1)
    Accessible.role: Accessible.PageTabList; Accessible.name: what + ": " + (list[at] ?? "")
    readonly property real one: (width - 6) / Math.max(1, list.length)
    Rectangle { visible: s.at >= 0; x: 3 + s.at * s.one; y: 3; width: s.one; height: s.height - 6; radius: 8; color: Tokens.line; border { width: 1; color: Tokens.edge } Behavior on x { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } } }
    Repeater {
        model: s.list
        Text {
            required property string modelData; required property int index
            x: 3 + index * s.one; width: s.one; height: s.height; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: modelData; color: index === s.at || area.containsMouse ? Tokens.ink : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 }
            Accessible.role: Accessible.PageTab; Accessible.name: modelData; Accessible.onPressAction: s.chosen(index)
            MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: s.chosen(parent.index) }
        }
    }
}
