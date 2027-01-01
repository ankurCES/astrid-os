import QtQuick
import Quickshell
import ".."

// Row: parts beside each other. Things to press stand close, all others get the same room, at most four in a line
Part {
    id: p
    readonly property var kids: card.kids(name); readonly property int n: kids.length
    readonly property bool close: kids.every(k => /^(Button|)$/.test(card.kind(k))) && kids.some(k => card.kind(k) === "Button")
    readonly property int each: n > 4 ? Math.ceil(n / Math.ceil(n / 4)) : Math.max(1, n)
    implicitHeight: flow.height
    Flow {
        id: flow
        width: p.width; spacing: p.close ? 10 : 28
        Repeater { model: ScriptModel { values: p.kids } Slot { required property string modelData; name: modelData; card: p.card; width: p.close ? implicitWidth : (p.width - 28 * (p.each - 1)) / p.each - 0.01 } }
    }
}
