import QtQuick

// A sign, a bar and a number: Left and Right, or the mouse on the bar. Enter, or a press on the sign, does what `pressed` says
Item {
    id: a
    property string sign; property string what; property real value: 0; property bool off: false; property real least: 0; signal moved(to: real); signal pressed()
    implicitHeight: 30; activeFocusOnTab: true
    function set(to) { moved(Math.max(least, Math.min(1, to))) }
    Keys.onLeftPressed: set(Math.round(value * 20 - 1) / 20); Keys.onRightPressed: set(Math.round(value * 20 + 1) / 20); Keys.onReturnPressed: e => { if (!e.isAutoRepeat) pressed() }
    Accessible.role: Accessible.Slider; Accessible.name: what + ", " + number.text + "%"; Accessible.focusable: true; Accessible.onIncreaseAction: set(value + 0.05); Accessible.onDecreaseAction: set(value - 0.05)
    Icon { anchors.verticalCenter: parent.verticalCenter; name: a.sign; tone: a.activeFocus ? Tokens.blue : Tokens.soft; TapHandler { onTapped: a.pressed() } }
    Rectangle {
        id: bar
        x: 30; width: a.width - 66; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter; color: Tokens.raise
        Rectangle { width: Math.max(6, parent.width * Math.min(1, a.value)); height: 6; radius: 3; color: a.off ? Tokens.faint : Tokens.ink }
        MouseArea { anchors { fill: parent; margins: -11 } cursorShape: Qt.PointingHandCursor; preventStealing: true; function to(e) { a.set((e.x - 11) / bar.width) } onPressed: e => to(e); onPositionChanged: e => to(e) }
    }
    Text { id: number; anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: Math.round(a.value * 100); color: Tokens.ink; font { family: Tokens.mono; pixelSize: 12 } }
}
