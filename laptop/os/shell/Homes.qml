import QtQuick
import Quickshell
import "hits.js" as H

// What stands in the outlines of programs that are still to come. An outline is a window of bin/flares with nothing in it, and its title is what belongs there: its name, then what can be done.
// From afar in those of all Flares, once they stand still: without a name a Flare where nobody was since signing in would look empty
Repeater {
    property ShellScreen on; readonly property int far: Niri.field?.distance ?? 2
    model: far > 1 || far && Niri.field.moving ? [] : [].concat(...Niri.field.flares.filter(f => !f.deleted && Niri.workspaces.some(w => w.id === f.workspace && w.output === on?.name && (far || w.is_active))).map(f => {
        const z = far ? f.rect.width / on.width : 1, x = far ? f.rect.x : 0, y = far ? f.rect.y : 0
        return f.things.map(t => ({ x: x + t.rect.x * z, y: y + t.rect.y * z, width: t.rect.width * z, height: t.rect.height * z, middle: f.middle.includes(t.id), window: Niri.windows.find(w => w.id === t.id) })).filter(t => t.window?.app_id === "astrid-home" && t.x >= x && t.x + t.width <= x + on.width * z)
    }))
    Column {
        required property var modelData
        readonly property var words: (modelData.window.title ?? "").split("\n"); readonly property bool afar: far > 0
        x: modelData.x + (afar ? 4 : 10); width: modelData.width - (afar ? 8 : 20); y: modelData.y + (modelData.height - height) / 2; spacing: 8; visible: width > 24
        component Word: Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; textFormat: Text.PlainText; wrapMode: Text.WordWrap; fontSizeMode: Text.HorizontalFit; minimumPixelSize: parent.afar ? 8 : font.pixelSize; maximumLineCount: 3; elide: Text.ElideRight; color: Tokens.soft; font { family: Tokens.face; pixelSize: parent.afar ? 12 : 15 } Accessible.role: Accessible.StaticText; Accessible.name: text }
        Word { text: H.flat(parent.words[0]); color: parent.modelData.middle ? Tokens.ink : Tokens.soft; font.pixelSize: parent.modelData.middle ? parent.afar ? 15 : 22 : parent.afar ? 12 : 15 }
        Word { text: H.flat(parent.words[1]); visible: parent.modelData.middle && !parent.afar && text !== "" }
    }
}
