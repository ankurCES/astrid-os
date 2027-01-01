import QtQuick
import QtQuick.Dialogs
import ".."

// Qt's own dialogs for a file and a folder. Only what is chosen here or typed counts as your choice
Item {
    id: q
    property bool folder; property string start; property string holds
    signal chosen(string path); signal done()
    readonly property var on: folder ? folders : files
    Palette { id: all; window: Tokens.line; windowText: Tokens.ink; base: Tokens.sheet; alternateBase: Tokens.raise; text: Tokens.ink; button: Tokens.raise; buttonText: Tokens.ink; brightText: Tokens.gold; light: Tokens.raise; midlight: Tokens.raise; mid: Tokens.faint; dark: Tokens.edge; shadow: Tokens.ground; highlight: Tokens.gold; highlightedText: Tokens.on; placeholderText: Tokens.soft; accent: Tokens.gold }
    function open() { Window.window.palette = all; on.open() }
    function path(url) { return decodeURIComponent(String(url).replace(/^file:\/\//, "")) }
    FolderDialog { id: folders; title: ({ picture: "Choose the folder with the photos", video: "Choose the folder with the videos", sound: "Choose the folder with the music", text: "Choose the folder with the documents" })[q.holds] ?? "Choose a folder"; acceptLabel: "Choose this folder"; currentFolder: q.start; onAccepted: { q.chosen(q.path(selectedFolder)); q.done() } onRejected: q.done() }
    FileDialog { id: files; title: "Choose a file"; currentFolder: q.start; onAccepted: { q.chosen(q.path(selectedFile)); q.done() } onRejected: q.done() }
}
