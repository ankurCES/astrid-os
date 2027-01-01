import QtQuick
import ".."

// Link: a place on the web, with the host it leads to
Part {
    id: p
    implicitHeight: 42; activeFocusOnTab: !d.no
    readonly property bool hot: area.containsMouse || activeFocus
    Accessible.role: Accessible.Link; Accessible.name: label + ", " + (d.words ?? ""); Accessible.onPressAction: go()
    function go() { if (!dead && !d.no) card.act(name) }
    Keys.onReturnPressed: e => { if (!e.isAutoRepeat) go() } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) go() }
    Rectangle { visible: p.hot; x: -12; width: p.width + 24; height: p.height; color: Tokens.raise }
    Part.Say { anchors { left: parent.left; right: to.left; rightMargin: 20; verticalCenter: parent.verticalCenter } text: p.label; color: p.hot ? Tokens.gold : Tokens.ink; font.pixelSize: 15; Accessible.ignored: true }
    Part.Say { id: to; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, p.width * 0.5); text: p.d.no || (p.d.words ?? ""); Accessible.ignored: true }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: p.forceActiveFocus(); onClicked: p.go() }
}
