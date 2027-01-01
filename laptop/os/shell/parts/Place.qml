import QtQuick
import ".."

// The place of a box that does not run: its name, what brings it back, and the same strip below. At rest it is drawn larger
FocusScope {
    id: p
    property var card; property bool rest: false; readonly property int wants: 466
    function settle(i) {}
    function reveal(item, y, h) {}
    function go(forward) {}
    component Say: Text { x: 28; width: parent.width - 56; elide: Text.ElideRight; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: p.rest ? 24 : 15 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    Say { visible: !p.rest; y: 22; text: p.card.name; color: Tokens.ink; font.pixelSize: 21; Accessible.role: Accessible.Heading }
    Say { id: says; y: p.rest ? 84 : 74; wrapMode: Text.Wrap; maximumLineCount: 3; text: p.card.place || "It starts" }
    Hex { x: 28; y: says.y + says.height + 24; visible: !p.rest && p.card.place !== ""; text: "Start"; focus: true; onPressed: if (p.card.armed) p.card.view.send({ do: "start", name: p.card.name }) }
    Rectangle {
        anchors.bottom: parent.bottom; width: parent.width; height: p.rest ? 48 : 24; color: Tokens.ground
        Rectangle { width: parent.width; height: 1; color: Tokens.edge }
        Say { anchors.verticalCenter: parent.verticalCenter; text: "Box. No network, no files"; font.pixelSize: p.rest ? 24 : 13 }
    }
}
