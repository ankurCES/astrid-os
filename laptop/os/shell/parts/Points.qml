import QtQuick
import ".."

// Map, in a file of another name: beside a Map.qml every `new Map()` in this folder would mean that file. The points of some rows, drawn by the ground of the world, flat and with north on top. A row is { name, words, at: [metres to the east, to the south], row }, and its point is only good to a kilometre, so there are no streets to be wrong about
Part {
    id: p
    property var rows: []; property int chosen: -1; readonly property bool empty: !d.wait && (instead !== "" || !rows.length)
    // From d itself: `instead` still has its old value here
    onDChanged: { const was = rows[chosen]?.name; rows = d.wait || d.instead ? [] : d.rows ?? []; chosen = was === undefined ? -1 : rows.findIndex(r => r.name === was); Qt.callLater(draw) }
    onWidthChanged: Qt.callLater(draw)
    implicitHeight: empty ? 34 : 334; activeFocusOnTab: rows.length > 0
    Accessible.role: Accessible.List; Accessible.name: [label, instead || d.words].filter(Boolean).join(", ")

    // Rows with the same point are one hexagon: { x, y, of: [their numbers] }
    readonly property var spots: { const all = new Map(); rows.forEach((r, i) => { const k = String(r.at), s = all.get(k); if (s) s.of.push(i); else all.set(k, { x: r.at[0], y: r.at[1], of: [i] }) }); return [...all.values()] }
    readonly property var here: spots.find(s => s.of.includes(chosen)) ?? null
    // All of them fit, and two that lie side by side are never closer than 22 px
    function draw() {
        if (!spots.length || !width) return
        const x = spots.map(s => s.x), y = spots.map(s => s.y), a = Math.min(...x), b = Math.max(...x), c = Math.min(...y), e = Math.max(...y)
        ground.px = (a + b) / 2; ground.py = (c + e) / 2; ground.mpp = Math.max(1000 / 22, (b - a) / (width - 160), (e - c) / (ground.height - 80))
        ground.points(spots.map(s => [s.x, s.y, Math.min(0.9, 0.35 + 0.12 * s.of.length)]), 9 * ground.mpp / 44)
    }
    function press(row) { if (!dead && row) card.act(name, row.row) }
    function step(e, by) { const to = chosen + by; if (to < 0 || to >= rows.length) { e.accepted = false; return } chosen = to; card.reveal(p, 0, height) }
    onActiveFocusChanged: chosen = activeFocus ? Math.max(0, chosen) : -1
    Keys.onUpPressed: e => step(e, -1); Keys.onDownPressed: e => step(e, 1)
    Keys.onReturnPressed: e => { if (!e.isAutoRepeat) press(rows[chosen]) } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) press(rows[chosen]) }

    Rectangle { visible: !p.empty; width: p.width; height: 300; radius: Tokens.round; color: Tokens.ground }
    Ground { id: ground; visible: p.rows.length > 0; width: p.width; height: 300; flat: true; mid: Qt.point(width / 2, height / 2); ends: Qt.vector4d(-2, -1, height + 1, height + 2) }

    // Names stand beside their hexagon where they cover nothing, the chosen one always
    FontMetrics { id: met; font { family: Tokens.face; pixelSize: 14 } }
    readonly property var names: {
        const at = spots.map(s => ground.where(s.x, s.y, 0)), taken = at.map(a => ({ x: a.x - 10, y: a.y - 10, w: 20, h: 20 })).concat({ x: 0, y: 262, w: 190, h: 38 })
        const free = (b, own) => b.x > 4 && b.x + b.w < width - 4 && !taken.some((t, i) => i !== own && b.x < t.x + t.w && t.x < b.x + b.w && b.y < t.y + t.h && t.y < b.y + b.h), out = spots.map(() => null)
        for (const i of spots.map((_, i) => i).sort((a, b) => (spots[b] === here) - (spots[a] === here))) {
            const s = spots[i], first = s === here ? chosen : s.of[0], text = rows[first].name + (s.of.length > 1 ? " and " + (s.of.length - 1) + " more" : ""), w = Math.min(220, Math.ceil(met.advanceWidth(text)) + 1), east = { x: at[i].x + 15, y: at[i].y - 10, w, h: 20 }, west = { x: at[i].x - 15 - w, y: at[i].y - 10, w, h: 20 }
            const b = free(east, i) ? east : free(west, i) ? west : s === here ? east.x + w < width ? east : west : null; if (b) { taken.push(b); out[i] = Object.assign({ text }, b) }
        }
        return out
    }
    Repeater {
        model: p.spots.length
        Part.Say {
            required property int index; readonly property var b: p.names[index] ?? null; readonly property var s: p.spots[index] ?? null; readonly property bool on: s !== null && s === p.here
            visible: b !== null; x: b?.x ?? 0; y: b?.y ?? 0; z: on ? 1 : 0; width: b?.w ?? 0; height: 20; verticalAlignment: Text.AlignVCenter; text: b?.text ?? ""; color: on && !p.old ? Tokens.ink : Tokens.soft
            Accessible.role: Accessible.Button; Accessible.onPressAction: p.press(p.rows[s?.of[0]])
            Rectangle { z: -1; x: -4; width: parent.width + 8; height: 20; color: Tokens.ground }
        }
    }
    Spots.Ring { readonly property var at: p.here ? ground.where(p.here.x, p.here.y, 0) : null; visible: at !== null; width: 28; height: 26; x: (at?.x ?? 0) - 14; y: (at?.y ?? 0) - 13 }

    // How far it is: a round number of miles, 50 to 150 px long
    Item {
        readonly property real miles: { const m = 50 * ground.mpp / 1609.34, ten = 10 ** Math.floor(Math.log10(m)); return [1, 2, 5, 10].map(n => n * ten).find(n => n >= m) ?? 10 * ten }
        visible: ground.visible; x: 14; y: 282; width: miles * 1609.34 / ground.mpp
        Rectangle { width: parent.width; height: 1; color: Tokens.soft } Rectangle { y: -4; width: 1; height: 5; color: Tokens.soft } Rectangle { x: parent.width - 1; y: -4; width: 1; height: 5; color: Tokens.soft }
        Part.Say { anchors { left: parent.right; leftMargin: 8; verticalCenter: parent.top } text: parent.miles.toLocaleString(Qt.locale("en_US"), "f", parent.miles < 1 ? 1 : 0) + (parent.miles === 1 ? " mile" : " miles"); font { family: Tokens.mono; pixelSize: 12 } }
    }

    // The row is fixed when the button goes down, as in a table
    MouseArea {
        property var down: null
        width: p.width; height: 300; enabled: p.rows.length > 0; hoverEnabled: true; cursorShape: under(mouseX, mouseY) ? Qt.PointingHandCursor : Qt.ArrowCursor
        function under(x, y) { let best = null, far = 18; for (const s of p.spots) { const a = ground.where(s.x, s.y, 0), r = Math.hypot(a.x - x, a.y - y); if (r < far) { far = r; best = s } } return best }
        function look(e) { const s = under(e.x, e.y); if (s ? !s.of.includes(p.chosen) : !p.activeFocus) p.chosen = s?.of[0] ?? -1; return s }
        onPositionChanged: e => { if (!pressed) look(e) } onExited: if (!p.activeFocus) p.chosen = -1
        onPressed: e => down = look(e) && !p.dead ? p.rows[p.chosen] : null; onReleased: e => { if (down && under(e.x, e.y)?.of.includes(p.chosen)) p.press(down); down = null } onCanceled: down = null
    }
    Part.Say {
        readonly property var r: p.rows[p.chosen] ?? null
        y: p.empty ? 0 : 304; height: p.empty ? 34 : 30; width: p.width; verticalAlignment: Text.AlignVCenter; Accessible.ignored: true
        text: p.instead || (r ? [[r.name, r.words].filter(Boolean).join(", "), p.dead ? "" : p.card.press(p.name, r.row)].filter(Boolean).join(". ") : [p.d.words || "Nothing on the map", p.d.more].filter(Boolean).join(". "))
    }
}
