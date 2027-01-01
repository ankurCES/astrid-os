import QtQuick
import ".."

// Table: a row for each thing. While the pointer or the keyboard is in one that can be pressed, its order stands still
Part {
    id: p
    readonly property var columns: d.columns ?? []; readonly property bool can: card.does(name) !== ""
    readonly property bool held: can && (area.containsMouse || activeFocus)
    property var rows: []; property int chosen: -1; property int most: 0
    onDChanged: take(); onHeldChanged: { if (!held) chosen = -1; take() }
    // Who stood there stays where it was, with its new values. What is gone turns faint until nobody is in the table
    function take() {
        const now = d.rows ?? []
        if (held && rows.length) { const left = new Map(now.map(r => [r.id, r])); rows = rows.map(r => { const n = left.get(r.id); left.delete(r.id); return n ?? Object.assign({}, r, { gone: true }) }).concat([...left.values()]) }
        else rows = now
        most = rows.length < most - 4 ? rows.length : Math.max(most, rows.length)       // a list that is one shorter for a moment moves nothing below it
        if (chosen >= rows.length) chosen = rows.length - 1
    }
    // As wide as the longest value of a column, the rest belongs to the first one with words
    readonly property int wide: Math.max(0, columns.findIndex(c => !c.right))
    readonly property var widths: {
        const long = (c, i) => Math.max(...rows.map(r => String(r.cells[i] ?? "").length), 0), w = columns.map((c, i) => Math.ceil(Math.max(c.title.length * 7.2, long(c, i) * (c.right ? 8.4 : 8.8), c.right ? 116 : 0)))
        const free = width - 24 * (w.length - 1), others = w.reduce((s, v, i) => i === wide ? s : s + v, 0), room = free - Math.min(Math.max(140, w[wide] ?? 0), free * 0.5)
        return w.map((v, i) => i === wide ? free - Math.min(others, room) : others > room ? v * room / others : v)
    }
    readonly property var lefts: widths.map((v, i) => widths.slice(0, i).reduce((s, w) => s + w + 24, 0))
    readonly property int high: 34
    implicitHeight: 28 + (instead || !rows.length ? high : most * high) + (more.text && !instead ? 26 : 0)
    activeFocusOnTab: can && rows.length > 0
    Accessible.role: Accessible.Table; Accessible.name: [label, instead || (rows.length ? rows.length + (rows.length === 1 ? " row" : " rows") : "Nothing there")].filter(Boolean).join(", ")

    function press(row) { if (!dead && row && !row.gone) card.act(name, row.row) }
    onActiveFocusChanged: if (activeFocus && chosen < 0) chosen = 0
    function step(e, by) { const to = chosen + by; if (to < 0 || to >= rows.length) { e.accepted = false; return } chosen = to; card.reveal(p, 28 + to * high, high) }
    Keys.onUpPressed: e => step(e, -1); Keys.onDownPressed: e => step(e, 1)
    Keys.onReturnPressed: e => { if (!e.isAutoRepeat) press(rows[chosen]) } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) press(rows[chosen]) }

    Repeater {
        model: p.columns.length
        Part.Say { required property int index; readonly property var c: p.columns[index]; x: p.lefts[index] ?? 0; width: p.widths[index] ?? 0; height: 28; horizontalAlignment: c?.right ? Text.AlignRight : Text.AlignLeft; text: c?.title ?? ""; font.pixelSize: 13; Accessible.ignored: true }
    }
    Part.Say { visible: !!p.instead || !p.rows.length; y: 28; height: p.high; width: p.width; verticalAlignment: Text.AlignVCenter; text: p.instead || "Nothing there"; font.pixelSize: 15; Accessible.ignored: true }
    Repeater {
        model: p.instead ? 0 : p.most
        Rectangle {
            id: row
            required property int index; readonly property var r: p.rows[index] ?? null; readonly property bool on: p.chosen === index && r !== null
            visible: r !== null; x: -12; y: 28 + index * p.high; width: p.width + 24; height: p.high; radius: Tokens.row; color: on ? Tokens.raise : "transparent"; border { width: on && p.activeFocus ? 2 : 0; color: Tokens.gold }
            Accessible.role: p.can ? Accessible.Button : Accessible.ListItem; Accessible.name: r ? p.columns.map((c, i) => c.title + " " + r.cells[i]).join(", ") + (row.on && does.text ? ", " + does.text : "") : ""; Accessible.onPressAction: p.press(r)
            Repeater {
                model: p.columns.length
                Text {
                    required property int index; readonly property var c: p.columns[index]
                    x: 12 + (p.lefts[index] ?? 0); width: (p.widths[index] ?? 0) - (index === p.wide && does.visible ? does.width + 16 : 0); height: p.high; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; horizontalAlignment: c?.right ? Text.AlignRight : Text.AlignLeft
                    text: row.r?.cells[index] ?? ""; textFormat: Text.PlainText; color: !p.old && !row.r?.gone && (index === p.wide || c?.right) ? Tokens.ink : Tokens.soft; font { family: c?.right ? Tokens.mono : Tokens.face; pixelSize: c?.right ? 14 : 15 } Accessible.ignored: true
                }
            }
            // In our words what a press does, beside the name so that it covers no figure
            Part.Say { id: does; visible: row.on && text !== "" && !row.r.gone; x: 12 + (p.lefts[p.wide] ?? 0) + (p.widths[p.wide] ?? 0) - width; height: p.high; verticalAlignment: Text.AlignVCenter; text: row.on && p.can ? p.card.press(p.name, row.r?.row) : ""; color: p.dead ? Tokens.soft : Tokens.gold; font { family: Tokens.mono; pixelSize: 12 } Accessible.ignored: true }
        }
    }
    // The row is fixed when the button goes down: whatever comes until it is let go, this one is meant
    MouseArea {
        id: area
        property var down: null
        y: 28; width: p.width; height: Math.max(0, p.rows.length * p.high); enabled: p.can && !p.instead; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        function at(y) { return Math.max(0, Math.min(p.rows.length - 1, Math.floor(y / p.high))) }
        onPositionChanged: e => { if (!pressed) p.chosen = at(e.y) } onPressed: e => { p.chosen = at(e.y); down = p.dead ? null : p.rows[p.chosen] }
        onReleased: e => { if (down && containsMouse && at(e.y) === p.chosen) p.press(down); down = null } onCanceled: down = null
    }
    Part.Say { id: more; visible: text !== "" && !p.instead; anchors.bottom: p.bottom; text: [p.d.rest, p.d.more].filter(Boolean).join(". "); font.pixelSize: 13 }
}
