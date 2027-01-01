import QtQuick
import ".."

// The keys of the desktop, as they stand in /etc/niri/config.kdl
Card {
    title: "Keys"
    Row {
        width: parent.width
        Repeater {
            model: [
                [["Super+Space", "opens and finds anything"], ["Super+Space, held", "hears what you say"], ["Super+Shift+Space", "hands free, on and off"], ["Hold Super", "names and numbers"], ["Super+1 to 9", "goes to that one"], ["Super+Tab", "the one before"], ["Super+arrows", "the one over there"], ["Super+Enter", "a second one beside it"], ["Super+F", "the whole width"], ["Super+Shift+F", "the whole screen"], ["Super+W", "closes it"], ["Super+R", "readable while it rests"], ["Super+O", "the other screen"], ["Ctrl+Space", "asks Astrid about it"], ["Super+Z", "all Flares from afar"]],
                [["Enter, Esc", "from there: in, back"], ["F2, Delete", "from there: name, delete"], ["Super+N", "a new Flare"], ["Super+Page Up/Down", "the next Flare"], ["Super+T", "a terminal"], ["Super+B", "Firefox"], ["Super+M", "mail"], ["Print", "a screenshot"], ["Super+A", "quick actions"], ["Super+Shift+A", "messages and music"], ["Super+L", "locks"], ["Esc, held", "stops Astrid"], ["Super+Esc", "the same at once"], ["Super+Y, held", "allows a change"], ["Ctrl+Shift+C, V", "copy, paste in a terminal"]]]
            Column {
                required property var modelData
                width: parent.width / 2
                Repeater {
                    model: parent.modelData
                    Item {
                        required property var modelData
                        width: parent.width; height: 26; Accessible.role: Accessible.StaticText; Accessible.name: modelData.join(": ")
                        component Word: Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; font { family: Tokens.face; pixelSize: 15 } }
                        Word { text: modelData[0]; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 12 } }
                        Word { x: 164; text: modelData[1]; color: Tokens.soft }
                    }
                }
            }
        }
    }
    Card.Say { text: "A Flare is a place of its own, for a project for example" }
}
