import QtQuick
import ".."

// Hours: how long today and this week, begun and ended by hand
Part {
    id: p
    readonly property var had: card.typed[name] ?? ({}); readonly property var spans: had.spans ?? []
    function turn() { const now = Math.round(Date.now() / 1000); card.set(name, d.running ? { since: 0, spans: now > had.since ? spans.concat([[had.since, now]]) : spans } : { since: now, spans }) }
    // One row for each time, in words, for whoever opens the table elsewhere
    function table() { const t = s => Qt.formatDateTime(new Date(s * 1000), "h:mm AP"); return spans.map(([from, to]) => ({ day: Qt.formatDate(new Date(from * 1000), "yyyy-MM-dd"), from: t(from), to: t(to), hours: ((to - from) / 3600).toFixed(2) })) }
    implicitHeight: col.height
    Accessible.role: Accessible.StaticText; Accessible.name: [label || card.name, d.running ? "running, " + d.figure : "", (d.today ?? "") + " today", (d.week ?? "") + " this week"].filter(Boolean).join(", ")
    Column {
        id: col
        width: p.width
        Part.Say { width: parent.width; text: p.d.running ? "Now" : "Today"; Accessible.ignored: true }
        Figure { width: parent.width; height: 52; text: p.d.figure ?? "" }
        Item { width: 1; height: 10 }
        Part.Line { visible: !!p.d.running; label: "Today"; value: p.d.today ?? "" }
        Part.Line { label: "This week"; value: p.d.week ?? "" }
        Item { width: 1; height: 16 }
        Row {
            spacing: 10
            Hex { text: p.d.running ? "Stop" : "Start"; lit: p.card.next === p.name; enabled: !p.dead; focus: true; onPressed: p.turn() }
            Hex { text: "Save as a table"; enabled: !p.dead && p.spans.length > 0; onPressed: p.card.order(p.name, { action: "table.save", args: { rows: p.table(), name: p.label || p.card.name }, typed: {} }) }
            Part.Say { height: 33; verticalAlignment: Text.AlignVCenter; text: p.card.told[p.name] ?? "" }
        }
    }
}
