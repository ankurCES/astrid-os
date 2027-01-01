import QtQuick
import ".."

// What all parts share. `d` is what language.js gives to draw, `card` the piece it stands in
FocusScope {
    id: p
    property var card; property string name; property var d: ({})
    property bool late: false; property bool dead: false        // 2 s without an answer; a press does nothing yet
    readonly property bool old: !!d.old
    // What stands in place of the value while there is none. Never a 0
    readonly property string instead: d.instead || (d.wait ? late ? "Reading" : "–" : "")
    readonly property string label: d.label ?? ""
    implicitWidth: 704

    component Say: Text { textFormat: Text.PlainText; elide: Text.ElideRight; color: Tokens.soft; font { family: Tokens.face; pixelSize: 14 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    component Digits: Say { color: Tokens.ink; font { family: Tokens.mono; pixelSize: 14 } }
    // The label on the left, the value on the right, both on one line that looks the same in all rows
    component Line: Item {
        property alias label: what.text; property alias value: much.text; property alias tone: much.color; property alias numbers: much.numbers
        width: parent?.width ?? 0; height: 42
        Say { id: what; anchors { left: parent.left; right: much.left; rightMargin: 20; verticalCenter: parent.verticalCenter } font.pixelSize: 15; Accessible.ignored: true }
        Digits { id: much; property bool numbers: true; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, parent.width * 0.66); font { family: numbers ? Tokens.mono : Tokens.face; pixelSize: numbers ? 14 : 15 } Accessible.ignored: true }
    }
}
