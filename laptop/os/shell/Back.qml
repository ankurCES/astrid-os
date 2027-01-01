import QtQuick
import Quickshell
import "hits.js" as H

// The back of a card, made from the check and never by her: where each figure comes from, what each button does, and the text itself
FocusScope {
    id: b
    property var card; property real side: 28; property alias flick: flick
    readonly property var rows: card.behind()
    function take() { edit.forceActiveFocus() }
    component Say: Text { textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Tokens.soft; font { family: Tokens.face; pixelSize: 14 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    Flickable {
        id: flick
        anchors.fill: parent; contentHeight: col.height + 40; clip: contentHeight > height; boundsBehavior: Flickable.StopAtBounds
        Column {
            id: col
            x: b.side; y: 12; width: b.width - 2 * b.side; spacing: 14
            Repeater {
                model: b.rows.length
                Item {
                    required property int index; readonly property var r: b.rows[index]
                    width: col.width; height: says.height
                    Say { width: 176; text: parent.r?.of ?? ""; wrapMode: Text.NoWrap; elide: Text.ElideRight; color: Tokens.ink }
                    Column { id: says; x: 200; width: parent.width - 200; spacing: 3; Say { width: parent.width; text: parent.parent.r?.says ?? ""; color: parent.parent.r?.wrong ? Tokens.rose : Tokens.ink } Say { visible: text !== ""; width: parent.width; text: parent.parent.r?.more ?? ""; font.pixelSize: 13 } }
                }
            }
            Item { width: 1; height: 6 }
            Rectangle { width: col.width; height: 1; color: Tokens.edge }
            Item {
                width: col.width; height: 33
                Say { height: 33; verticalAlignment: Text.AlignVCenter; text: "As it is written" }
                Hex { id: edit; anchors.right: parent.right; text: "Edit"; focus: true; onPressed: b.card.edit() }
            }
            // To read and to copy, not to change: that is what the editor is for
            TextEdit { width: col.width; readOnly: true; selectByMouse: true; activeFocusOnTab: false; text: H.tail(b.card.text, 2000); textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: "#111111"; font { family: Tokens.mono; pixelSize: 13 } Accessible.role: Accessible.StaticText; Accessible.name: "The text of this piece" }
        }
    }
    Rectangle { visible: flick.contentHeight > flick.height + 1; x: b.width - 6; y: flick.visibleArea.yPosition * flick.height; width: 2; height: flick.visibleArea.heightRatio * flick.height; color: Tokens.faint }
}
