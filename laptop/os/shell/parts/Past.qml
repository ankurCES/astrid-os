import QtQuick
import ".."

// Trend: the past of one value, kept while somebody sees it. What nobody saw is a gap
Part {
    id: p
    readonly property var seen: card.trace(name, d); readonly property bool some: seen.points.length > 1
    implicitHeight: 128
    Accessible.role: Accessible.Chart; Accessible.name: label + ", " + (instead || (some ? "between " + seen.low + " and " + seen.top : "begins now"))
    Part.Say { width: p.width - 160; text: p.label; Accessible.ignored: true }
    component Bound: Part.Digits { visible: p.some; anchors.right: p.right; color: Tokens.soft; font.pixelSize: 13; Accessible.ignored: true }
    Bound { text: p.seen.top; y: 26 } Bound { text: p.seen.low; y: 105 }
    Graph { visible: p.some; y: 30; width: p.width - 116; height: 90; color: p.old ? Tokens.faint : Tokens.gold; points: p.seen.points }
    Part.Say { visible: !p.some; y: 28; height: 34; verticalAlignment: Text.AlignVCenter; text: p.instead || "Begins now"; font.pixelSize: 15; Accessible.ignored: true }
    Rectangle { y: 126; width: p.width; height: 1; color: Tokens.edge }
}
