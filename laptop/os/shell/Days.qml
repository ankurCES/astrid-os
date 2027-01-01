import QtQuick
import Quickshell

// The last 14 days: a small column for each hour in which something was heard, and two corners around the chosen day. Without one all days count
Item {
    id: d
    property var hours: []; property string day: ""; property date now: new Date()
    signal pressed(day: string)
    readonly property real one: 57; readonly property real most: Math.max(1, ...hours); readonly property int at: { for (let i = 0; i < 14; i++) if (dateOf(i) === day) return i; return -1 }
    function dateOf(i) { return Qt.formatDate(when(i), "yyyy-MM-dd") }
    function when(i) { return new Date(now.getFullYear(), now.getMonth(), now.getDate() - 13 + i, 12) }
    width: 14 * one; height: 50
    Repeater {
        model: 336
        Rectangle {
            required property int index; readonly property real v: d.hours[index] ?? 0; readonly property bool lit: d.at < 0 || Math.floor(index / 24) === d.at
            x: index * d.one / 24; width: 1.7; height: v ? 3 + 21 * Math.sqrt(v / d.most) : 1; y: 26 - height; color: !v ? "#2a2a33" : !lit ? "#3a3a44" : d.at < 0 ? "#8f8e96" : Tokens.ink
        }
    }
    Repeater {
        model: 14
        Text {
            required property int index
            x: index * d.one; y: 30; text: index === 13 ? "Today" : Qt.formatDate(d.when(index), index % 7 ? "ddd" : "MMM d"); color: index === d.at ? Tokens.ink : index === 13 ? Tokens.soft : "#64636d"; textFormat: Text.PlainText; font { family: Tokens.face; pixelSize: 12 }
            Accessible.role: Accessible.Button; Accessible.selectable: true; Accessible.selected: index === d.at; Accessible.name: (index === 13 ? "Today, " : "") + Qt.formatDate(d.when(index), "dddd, MMMM d"); Accessible.onPressAction: d.pressed(d.dateOf(index))
        }
    }
    Spots.Corners { visible: d.at >= 0; size: 10; x: d.at * d.one - 7; y: -7; width: d.one + 4; height: 60 }
    MouseArea { x: -8; y: -10; width: parent.width + 16; height: parent.height + 14; cursorShape: Qt.PointingHandCursor; onClicked: e => d.pressed(d.dateOf(Math.max(0, Math.min(13, Math.floor((e.x - 8) / d.one))))) }
}
