import QtQuick
import ".."

// Button. Below it in our words what it does, and then how it went
Part {
    id: p
    readonly property string says: card.told[name] || (d.known ? "" : d.no) || (d.words ?? "")
    implicitWidth: Math.max(hex.implicitWidth, says ? Math.min(under.implicitWidth, 320) : 0); implicitHeight: 33 + (says ? 26 : 0)
    Hex { id: hex; property var down: null; text: p.label; lit: p.card.next === p.name; enabled: !p.dead && !p.d.no; focus: true; onPressed: { p.card.order(p.name, down ?? p.card.fix(p.name)); down = null } }
    // What it does is fixed when the button goes down
    Item { anchors.fill: hex; PointHandler { onActiveChanged: if (active) hex.down = p.card.fix(p.name); else Qt.callLater(() => hex.down = null) } }
    Part.Say { id: under; visible: text !== ""; y: 41; width: p.width; text: p.says; font.pixelSize: 13 }
}
