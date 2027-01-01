import QtQuick
import Quickshell
import Quickshell.Io
import "language.js" as L
import "tables.js" as Tables

// A ready text of pieces/rows as a row of the Line with a true figure. In a file of its own, loaded when somebody types such a word: the language and a text hold 15 MB, and the shell runs all day
Scope {
    id: r
    property string source
    readonly property var piece: file.text() ? L.read(file.text(), Tables.T) : null
    readonly property string first: piece?.order.find(n => /^(Stat|Progress|Trend)$/.test(piece.parts[n].part)) ?? ""
    readonly property var want: first ? L.wants(piece, { read: {}, typed: {}, now: 0 })[0] ?? null : null
    property var seen: null; property bool asked: false
    readonly property string said: {
        if (!want) return ""
        const s = L.shown(piece, first, { read: seen ? { [want.key]: seen } : {}, typed: {}, now: seen?.at ?? 0 })
        return piece.title + ": " + (!seen ? "–" : s.silent ? "No reading: " + s.silent : [s.figure, s.unit, s.label === piece.title ? "" : s.label.toLowerCase()].filter(Boolean).join(" "))
    }
    function look() { if (asked) return; asked = true; Keeper.ask({ do: "reading", source: want.source, args: want.args }, a => { if (!r) return; asked = false; if (a.error) Keeper.away = true; else seen = a.reading }) }
    function make(why) { const old = Keeper.kept.find(x => x.name === piece.title); if (old) Keeper.open(old.name); else Keeper.make(file.text(), why) }
    FileView { id: file; path: r.source && Quickshell.shellPath("../pieces/rows/" + r.source + ".piece"); printErrors: false }
    Timer { running: r.want !== null; interval: 2000; repeat: true; triggeredOnStart: true; onTriggered: r.look() }      // a figure that stands still would soon be untrue
}
