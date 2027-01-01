import QtQuick
import ".."
import "../hits.js" as H

// Lines: what a program wrote, as it is. The newest stand last
Part {
    id: p
    implicitHeight: col.height
    Column {
        id: col
        width: p.width; spacing: 8
        Part.Say { visible: text !== ""; width: parent.width; text: p.label }
        Part.Say { visible: !!p.instead; width: parent.width; text: p.instead; font.pixelSize: 15 }
        Text { visible: !p.instead; width: parent.width; text: H.tail(p.d.words, 200) || "Nothing there"; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere; color: p.old ? Tokens.faint : Tokens.ink; lineHeight: 1.35; font { family: Tokens.mono; pixelSize: 13 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    }
}
