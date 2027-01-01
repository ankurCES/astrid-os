import QtQuick
import ".."

// Progress: how much of the whole
Part {
    id: p
    implicitHeight: 50
    Accessible.role: Accessible.ProgressBar; Accessible.name: [label, instead || value].join(", ")
    readonly property string value: [d.figure, d.unit].filter(Boolean).join(" ") + (d.of ? " of " + d.of : "")
    Part.Line { label: p.label; value: p.instead || p.value; tone: p.instead ? Tokens.soft : p.old ? Tokens.faint : Tokens.ink; numbers: !p.instead }
    Rectangle { y: 38; width: p.width; height: 4; color: Tokens.raise
        Rectangle { width: parent.width * Math.max(0, Math.min(1, p.d.share ?? 0)); height: 4; color: p.old ? Tokens.faint : Tokens.gold } }
}
