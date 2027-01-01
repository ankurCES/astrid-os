import QtQuick

// What a key does, in a few words of which the first one is the key: "Enter opens"
Row {
    property string text; readonly property int cut: (text + " ").indexOf(" ")
    spacing: 7
    Rectangle { width: key.width + 12; height: 19; radius: 6; color: Tokens.raise; Text { id: key; anchors.centerIn: parent; text: parent.parent.text.slice(0, parent.parent.cut); textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 12 } } }
    Text { height: 19; verticalAlignment: Text.AlignVCenter; text: parent.text.slice(parent.cut + 1); textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 13 } }
}
