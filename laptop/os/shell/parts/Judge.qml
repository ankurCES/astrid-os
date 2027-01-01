import QtQuick
import ".."

// State: one thing that is well or not, in words. The first of a card says it large
Part {
    id: p
    readonly property bool large: card.lead === name; readonly property string said: instead || (d.words ?? "")
    readonly property color tone: instead || old ? Tokens.soft : d.on ? Tokens.ink : Tokens.rose
    implicitHeight: large ? 72 : 42
    Accessible.role: Accessible.StaticText; Accessible.name: label + ", " + said
    Column {
        visible: p.large; width: p.width
        Part.Say { width: parent.width; text: p.label; Accessible.ignored: true }
        Part.Say { width: parent.width; height: 52; verticalAlignment: Text.AlignVCenter; text: p.said; color: p.tone; font { pixelSize: p.instead ? 15 : 34; letterSpacing: p.instead ? 0 : -0.4 } Accessible.ignored: true }
    }
    Part.Line { visible: !p.large; label: p.label; value: p.said; numbers: false; tone: p.tone }
}
