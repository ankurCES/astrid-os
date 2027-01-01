import QtQuick
import ".."

// Stat and Time: what it is, how much, and what is said about it
Part {
    id: p
    implicitHeight: col.height
    Accessible.role: Accessible.StaticText; Accessible.name: [label, instead || [d.figure, d.unit].filter(Boolean).join(" "), old ? d.ago : "", d.note].filter(Boolean).join(", ")
    Column {
        id: col
        width: p.width
        Part.Say { visible: text !== ""; width: parent.width; text: p.label; Accessible.ignored: true }
        Item {
            width: parent.width; height: 52
            Figure { id: f; visible: !p.instead || dash; readonly property bool dash: !!p.d.wait && !p.late; width: parent.width - (p.old ? ago.implicitWidth + 14 : 0); text: dash ? "–" : p.d.figure ?? ""; unit: dash ? "" : p.d.unit ?? ""; color: p.old || p.d.wait ? Tokens.faint : Tokens.ink; soft: p.old ? Tokens.faint : Tokens.soft }
            Part.Say { id: ago; visible: p.old; font { family: Tokens.mono; pixelSize: 13 } x: f.implicitWidth + 14; y: 41 - baselineOffset; text: p.d.ago ?? ""; Accessible.ignored: true }
            Part.Say { visible: p.instead && !f.dash; width: parent.width; height: 48; verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap; maximumLineCount: 2; text: p.instead; font.pixelSize: 15; Accessible.ignored: true }
        }
        Part.Say { visible: text !== ""; width: parent.width; text: p.d.note ?? ""; font.pixelSize: 13; Accessible.ignored: true }
    }
}
