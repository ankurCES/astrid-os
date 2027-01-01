import QtQuick
import ".."

// Text: her words, with what the system filled in
Part {
    id: p
    implicitHeight: t.implicitHeight
    Part.Say { id: t; width: p.width; wrapMode: Text.Wrap; elide: Text.ElideNone; lineHeight: 1.25; text: p.instead || (p.d.words ?? ""); color: p.instead || p.old ? Tokens.soft : Tokens.ink; font.pixelSize: 15 }
}
