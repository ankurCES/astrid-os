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
    Rectangle { visible: p.hot; x: -12; width: p.width + 24; height: p.height; radius: Tokens.row; color: Tokens.raise; border { width: p.activeFocus ? 2 : 0; color: Tokens.gold } }
    Part.Say { anchors { left: parent.left; right: to.left; rightMargin: 20; verticalCenter: parent.verticalCenter } text: p.label; color: Tokens.blue; font.pixelSize: 15; Accessible.ignored: true }
    Part.Say { id: to; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, p.width * 0.5); text: p.d.no || (p.d.words ?? ""); font { family: p.d.no ? Tokens.face : Tokens.mono; pixelSize: 13 } Accessible.ignored: true }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: p.forceActiveFocus(); onClicked: p.go() }
}
