import QtQuick
import "hits.js" as H

// The rows of a sheet. Only those in sight are drawn. Where each one stands is known before, so nothing jumps when others come or go
Item {
    id: r
    property var w; property var list: []; property string cur; property var marked: []; property bool all: false; property string naming; property var opened: ({})
    property real head: 0; property real low: 0; readonly property bool slim: width < 560; property bool over: false       // over: a text stands below
    property int names: 148
    signal pressed(string id, int how); signal named(string text)       // how: 0 the row itself, 1 with Ctrl, 2 with Shift
    // Rows that are files can be dragged out, with a mouse: a finger moves the page
    property bool held: false; function pulls(id) { return !!w.s.files && !!id && (id[0] !== "/" || id.startsWith("/x/")) && !(all && w.s.more) }
    function take(id) {
        const l = (all ? list.map(x => x.id) : marked.includes(id) ? marked : [id]).filter(pulls)
        out.Drag.mimeData = { "text/uri-list": l.map(x => w.s.files + (x[0] === "/" ? x.slice(3).replace(/../g, "%$&") : encodeURIComponent(x)) + "\r\n").join("") }; out.Drag.active = true; held = false
    }
    Item { id: out; Drag.dragType: Drag.Automatic; Drag.supportedActions: Qt.CopyAction }
    readonly property var lines: lay(list, width, opened, names, over)
    height: lines.length ? lines[lines.length - 1].y + lines[lines.length - 1].h : 0

    Text { id: probe; visible: false; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; textFormat: Text.PlainText; font { family: Tokens.face; pixelSize: 15 } lineHeight: 22; lineHeightMode: Text.FixedHeight }
    FontMetrics { id: wide; font: probe.font } FontMetrics { id: tight; font { family: Tokens.mono; pixelSize: 13 } }
    readonly property int reads: wide.advanceWidth("0") * 62; property var known: ({})
    function high(row, width) {
        const t = H.plain(row.note || row.text), k = known[row.id]; if (k && k.t === t && k.width === width) return k.h
        measure(row.id, t, width); return known[row.id].h
    }
    signal measure(string id, string t, int width); onMeasure: (id, t, width) => { probe.width = width; probe.text = t; known[id] = { t, width, h: probe.contentHeight } }        // a signal, or the rows would hang on the height of the last text that was measured
    function unfolded(row) { return row.kind === "text" && (opened[row.id] ?? row.open ?? false) }
    function lay(list, width) {
        const slim = width < 560, out = []; let y = 0, group = null
        for (const row of list) {
            const k = row.kind
            if (k === "word") {       // words stand behind each other in one line, and in as many as they need
                const long = Math.min(width - 3, wide.advanceWidth(H.flat(row.text)) + 15)
                if (!group || group.x + long > width) { group = { y, h: 38.5, x: 0, words: [] }; out.push(group); y += group.h }
                group.words.push({ row, x: group.x, long }); group.x += long; continue
            }
            group = null
            const h = k === "head" ? over && row === list[list.length - 1] ? 49 : 37 : k === "diff" || k === "line" ? 24 : unfolded(row) ? 16 + high(row, Math.min(reads, row.note && !slim ? width - names - 36 - Math.max(16, tight.advanceWidth(ends(row)) + 16) : width - 20)) + (slim && row.note ? 24 : 0) : 38.5
            out.push({ y, h, row }); y += h
        }
        return out
    }
    function ends(row) { const l = (row.end ?? "").split("\t").map(H.flat); return slim ? l[l.length - 1] : (width < 640 ? l.slice(-2) : l).join("    ") }
    function place(id) { const l = lines.find(l => (l.words ?? [l]).some(x => x.row.id === id)); return l ? { y: l.y, h: l.h } : null }
    function find(y) { let a = 0, b = lines.length; while (a < b) { const m = a + b >> 1; lines[m].y + lines[m].h > y ? b = m : a = m + 1 } return a }
    function idAt(y) { const l = lines[find(y)]; return l?.row?.id ?? "" }
    readonly property int first: find(head); readonly property int pool: Math.max(0, Math.min(lines.length, Math.ceil((low - head) / 24) + 2))
    function chosen(id) { return id !== "" && (all || id === cur || marked.includes(id)) }
    function tone(row, other) { return row.tone === "bad" ? Tokens.rose : row.tone === "good" ? Tokens.good : row.tone === "faint" ? Tokens.soft : other }

    Repeater {
        model: r.pool
        Rectangle {
            id: d
            required property int index
            readonly property int n: r.first + ((index - r.first) % r.pool + r.pool) % r.pool; readonly property var line: r.lines[n] ?? null; readonly property var row: line?.row ?? null; readonly property string kind: row?.kind ?? ""
            readonly property bool mono: kind === "diff" || kind === "line"; readonly property bool open: row !== null && r.unfolded(row); readonly property bool on: row !== null && kind !== "head" && kind !== "diff" && r.chosen(row.id); readonly property bool lone: !row?.note       // no middle: the name has the whole line
            readonly property int step: (row?.step ?? 0) * 16; readonly property string note: open ? H.plain(row.note ?? "") : H.flat((row?.note ?? "").slice(0, 400)); readonly property bool writes: row !== null && r.naming === row.id
            visible: line !== null; y: line?.y ?? 0; width: r.width; height: line?.h ?? 0; color: "transparent"
            Rectangle { anchors { fill: parent; topMargin: d.mono ? 0 : 1; bottomMargin: d.mono ? 0 : 1 } radius: d.kind === "diff" ? 0 : d.mono ? 6 : Tokens.row; color: d.kind === "diff" ? /^\+/.test(d.row.text) ? Qt.alpha(Tokens.good, .1) : /^-/.test(d.row.text) ? Qt.alpha(Tokens.rose, .1) : "transparent" : d.on ? Tokens.raise : area.containsMouse ? Qt.alpha(Tokens.raise, .5) : "transparent" }
            Accessible.role: Accessible.ListItem; Accessible.name: row ? [row.text, row.note, row.end].filter(Boolean).join(", ") : ""; Accessible.selected: on; Accessible.onPressAction: r.pressed(row.id, 0)
            Text {
                id: name; x: 10 + d.step; width: d.mono ? r.width - x - 10 : d.lone || r.slim ? right.x - 16 - x : r.names - d.step; horizontalAlignment: Text.AlignLeft; visible: d.row !== null && !d.writes; elide: d.mono ? Text.ElideNone : Text.ElideRight; clip: d.mono; textFormat: Text.PlainText
                y: d.kind === "head" ? d.height - 23 : d.open ? 9 : 0; height: d.kind === "head" ? 19 : d.open && !d.lone ? 22 : d.height - y; verticalAlignment: d.open ? Text.AlignTop : Text.AlignVCenter
                wrapMode: d.open && d.lone ? Text.WrapAtWordBoundaryOrAnywhere : Text.NoWrap; lineHeight: d.open ? 22 : 1; lineHeightMode: d.open ? Text.FixedHeight : Text.ProportionalHeight
                text: !d.row ? "" : d.mono ? H.plain(d.row.text).replace(/\t/g, "    ") : d.open && d.lone ? H.plain(d.row.text) : H.flat(d.row.text)
                color: !d.row ? "transparent" : d.kind === "head" ? Tokens.soft : d.kind === "diff" ? /^\+/.test(d.row.text) ? Tokens.good : /^-/.test(d.row.text) ? Tokens.rose : /^@@/.test(d.row.text) ? Tokens.cyan : Tokens.soft : r.tone(d.row, Tokens.ink)
                font { family: d.mono ? Tokens.mono : Tokens.face; pixelSize: d.mono ? 14 : d.kind === "head" ? 13 : 15; weight: d.kind === "head" ? 600 : 400 }
            }
            Text {
                id: note; horizontalAlignment: Text.AlignLeft; visible: !d.writes && d.note !== "" && !d.mono && (!r.slim || d.open || !d.row.text); readonly property bool below: d.open && r.slim
                x: below ? 10 : 10 + r.names + 16; y: d.open ? below ? 33 : 9 : 0; width: d.open ? Math.min(r.reads, below ? r.width - 20 : right.x - 16 - x) : right.x - 16 - x; height: d.height - y; verticalAlignment: d.open ? Text.AlignTop : Text.AlignVCenter
                text: d.note; textFormat: Text.PlainText; wrapMode: d.open ? Text.WrapAtWordBoundaryOrAnywhere : Text.NoWrap; elide: d.open ? Text.ElideNone : Text.ElideRight; lineHeight: d.open ? 22 : 1; lineHeightMode: d.open ? Text.FixedHeight : Text.ProportionalHeight
                color: r.tone(d.row ?? {}, d.on || d.open || d.row?.gold ? Tokens.ink : Tokens.soft); font: probe.font
            }
            Text { id: right; visible: !d.writes; anchors { right: parent.right; rightMargin: 10 } y: d.open ? 8 : 0; height: d.open ? 22 : parent.height; verticalAlignment: Text.AlignVCenter; width: d.mono ? 0 : Math.min(implicitWidth, r.width * 0.45); horizontalAlignment: Text.AlignRight; elide: Text.ElideMiddle; text: d.row ? r.ends(d.row) : ""; textFormat: Text.PlainText; color: Tokens.soft; font: tight.font }
            Loader { active: d.writes; x: d.step; y: 2; width: parent.width * 0.6; height: 34; sourceComponent: Entry { hint: "New name"; input.activeFocusOnTab: false; onDone: r.named(text); Component.onCompleted: { text = d.row.text; take(); const dot = text.lastIndexOf("."); input.select(0, dot > 0 ? dot : text.length) } Keys.onEscapePressed: r.named("") } }
            Rectangle { visible: d.row?.gold ?? false; x: 2; y: 9; width: 3; height: parent.height - 18; radius: 1.5; color: Tokens.gold }
            MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; enabled: d.row !== null && d.kind !== "head" && d.kind !== "diff" && !d.writes; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; drag.target: r.held ? out : null; drag.onActiveChanged: if (drag.active) Qt.callLater(r.take, d.row.id)        // later, as Qt ends when the target goes away while it still drags
                onPressed: e => r.held = r.pulls(d.row.id) && e.source === Qt.MouseEventNotSynthesized; onReleased: r.held = false; onCanceled: r.held = false; onClicked: e => r.pressed(d.row.id, e.modifiers & Qt.ControlModifier ? 1 : e.modifiers & Qt.ShiftModifier ? 2 : 0); onDoubleClicked: {} }        // so its second click is none: the next sheet stands under it by then
            Repeater {
                model: d.line?.words ?? []
                Rectangle {
                    id: word; required property var modelData; readonly property var row: modelData.row; readonly property bool on: r.chosen(row.id)
                    x: modelData.x + 2.5; y: 2; width: modelData.long; height: 34; radius: Tokens.row; color: on ? Tokens.raise : hot.containsMouse ? Qt.alpha(Tokens.raise, .5) : "transparent"
                    Text { x: 7.5; width: parent.width - 8; height: parent.height; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: H.flat(word.row.text); textFormat: Text.PlainText; color: word.on ? Tokens.ink : r.tone(word.row, Tokens.soft); font: probe.font }
                    Rectangle { visible: word.row.gold ?? false; y: 9; width: 3; height: 16; radius: 1.5; color: Tokens.gold }
                    MouseArea { id: hot; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: r.pressed(word.row.id, 0); onDoubleClicked: {} }
                }
            }
        }
    }
}
