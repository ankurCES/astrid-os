import QtQuick
import Quickshell
import ".."

// Chart: lying bars for names, standing ones or a line for what goes along a time
Part {
    id: p
    readonly property var rows: d.rows ?? []; readonly property real most: Math.max(...rows.map(r => r.value ?? 0), 0) || 1; readonly property var reach: card.span(rows.map(r => r.value))
    readonly property int weight: ["thin", "normal", "thick"].indexOf(d.weight ?? "normal"); readonly property bool lying: (d.shape ?? "bars") === "bars"
    readonly property real step: rows.length ? width / rows.length : 0
    readonly property int each: Math.max(1, Math.ceil(Math.max(...rows.map(r => r.name.length), 1) * 7.5 / Math.max(1, step)))     // which names there is room for
    readonly property string best: rows.reduce((a, r) => (r.value ?? -Infinity) > (a?.value ?? -Infinity) ? r : a, null)?.words ?? ""
    readonly property string worst: rows.reduce((a, r) => (r.value ?? Infinity) < (a?.value ?? Infinity) ? r : a, null)?.words ?? ""
    implicitHeight: 28 + (instead || !rows.length ? 34 : lying ? rows.length * 30 : 156) + (d.more && !instead ? 26 : 0)
    Accessible.role: Accessible.Chart; Accessible.name: label + ", " + (instead || rows.map(r => r.name + " " + r.words).join(", "))
    Part.Say { width: p.width - 140; text: p.label; Accessible.ignored: true }
    Part.Digits { visible: !p.lying && !p.instead && p.rows.length > 0; anchors.right: p.right; text: p.best && (p.d.shape === "line" && p.reach.low ? p.worst + " to " : "up to ") + p.best; color: Tokens.soft; font.pixelSize: 12; Accessible.ignored: true }
    Part.Say { visible: p.instead || !p.rows.length; y: 28; height: 34; verticalAlignment: Text.AlignVCenter; text: p.instead || "Nothing there"; font.pixelSize: 15; Accessible.ignored: true }
    Repeater {
        model: p.instead ? 0 : p.lying ? p.rows.length : 0
        Item {
            required property int index; readonly property var r: p.rows[index] ?? ({ name: "", words: "", value: 0 })
            y: 28 + index * 30; width: p.width; height: 30
            Part.Say { width: parent.width * 0.3 - 16; anchors.verticalCenter: parent.verticalCenter; text: parent.r.name; color: Tokens.ink; font.pixelSize: 15; Accessible.ignored: true }
            Part.Digits { id: said; anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: parent.r.words; color: p.old ? Tokens.soft : Tokens.ink; Accessible.ignored: true }
            Rectangle { x: parent.width * 0.3; anchors.verticalCenter: parent.verticalCenter; height: [3, 8, 16][p.weight]; radius: Math.min(3, height / 2); width: Math.max(parent.r.value > 0 ? 1 : 0, (parent.width * 0.7 - 120) * Math.max(0, parent.r.value ?? 0) / p.most); color: p.old ? Tokens.faint : Tokens.gold }
        }
    }
    Item {
        visible: !p.lying && !p.instead && p.rows.length > 0; y: 28; width: p.width; height: 150
        Repeater {
            model: p.d.shape === "columns" && !p.instead ? p.rows.length : 0
            Rectangle {
                required property int index; readonly property real v: p.rows[index]?.value ?? 0
                width: Math.max(1, Math.min(56, p.step * [0.24, 0.5, 0.84][p.weight])); x: (index + 0.5) * p.step - width / 2; height: Math.max(v > 0 ? 1 : 0, 122 * Math.max(0, v) / p.most); y: 124 - height; topLeftRadius: 3; topRightRadius: 3; color: p.old ? Tokens.faint : Tokens.gold
            }
        }
        Graph { visible: p.d.shape === "line"; width: p.width; height: 124; weight: [1, 1.6, 3][p.weight]; end: false; color: p.old ? Tokens.faint : Tokens.gold; points: visible ? p.rows.map((r, i) => [(i + 0.5) / p.rows.length, p.reach.at(r.value)]) : [] }
        Rectangle { y: 125; width: p.width; height: 1; color: Tokens.edge }
        Repeater {
            model: p.lying || p.instead ? 0 : p.rows.length
            Part.Digits { required property int index; visible: index % p.each === 0; x: Math.max(0, Math.min(p.width - width, (index + 0.5) * p.step - width / 2)); y: 131; text: p.rows[index]?.name ?? ""; color: Tokens.soft; font { family: Tokens.face; pixelSize: 12 } Accessible.ignored: true }
        }
    }
    Part.Say { id: more; visible: !!p.d.more && !p.instead; anchors.bottom: p.bottom; text: p.d.more ?? ""; font.pixelSize: 13 }
}
