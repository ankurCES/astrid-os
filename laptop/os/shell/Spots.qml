import QtQuick
import QtQuick.Shapes
import Quickshell
import "hits.js" as F

// What stands in the world: this computer, the devices, machines and guests, and the one thing that is chosen. One hexagon for all: full is heard from today or on now, outline is older or off, twice as large with its name inside is this computer.
// A thing is { id, name, note, at: [x, y] or null, high, on, me, inside, small, dim }. Where each stands is worked out in one place, `plan`, anew for each picture that moves
Item {
    id: s
    required property Ground ground; property var things: []; property var towns: []; property string chosen: ""; property bool lives: false      // lives: from now on who changes places glides there
    readonly property var known: { const o = {}; for (const t of things) o[t.id] = t; return o }
    readonly property real r: 22; readonly property real big: 50; readonly property var was: ({ })        // was: how each stood last, so that nothing jumps while the ground moves

    // The width of the words of each thing, at most what there is room for
    readonly property var wide: { const o = {}; for (const t of things) o[t.id] = Math.ceil(Math.max(met.advanceWidth(t.name), small.advanceWidth(t.note))) + 1; return o }
    FontMetrics { id: met; font { family: Tokens.face; pixelSize: 15 } } FontMetrics { id: small; font { family: Tokens.face; pixelSize: 13 } }

    readonly property var plan: {
        const out = { at: {}, towns: [], more: null, crowd: null }, W = width, H = height, me = things.find(t => t.me), byName = (a, b) => F.fold(a.name) < F.fold(b.name) ? -1 : 1, taken = [{ x: W / 2 - 420, y: H - 150, w: 840, h: 150 }]
        const free = b => b.x > 16 && b.x + b.w < W - 16 && b.y > 128 && !taken.some(t => b.x < t.x + t.w && t.x < b.x + b.w && b.y < t.y + t.h && t.y < b.y + b.h)
        // side: where its words are. x, y: the middle of the hexagon, stem: how far below it the ground is
        const put = (t, role, x, y, side, more) => {
            const m = more ?? {}, w = Math.min(wide[t.id], m.most ?? 200), rr = m.r ?? r, off = rr + (m.gap ?? 16), box = side === "in" ? { x: x - big, y: y - big, w: 2 * big, h: 2 * big } : side === "up" || side === "down" ? { x: x - w / 2 - 7, y: side === "up" ? y - rr - 54 : y + rr + 6, w: w + 14, h: 43 } : { x: side === "east" ? x - rr - 9 : x - off - w - 7, y: y - Math.max(rr, 22), w: rr + 9 + off + w + 7, h: Math.max(2 * rr, 44) }
            taken.push(box); return out.at[t.id] = Object.assign({ role, x, y, side, w, r: rr, stem: 0, box, off }, m)
        }
        const foot = t => ground.where(t.at[0], t.at[1], t.high ?? 0), here = me?.at ? foot(me) : null, bare = !things.some(t => t.at), close = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) < 90

        // ---- around this computer: who is at the same place, and who is in it
        const near = here ? things.filter(t => !t.me && !t.small && t.at && close(foot(t), here)).sort(byName) : [], round = near.concat(things.filter(t => t.inside && !near.includes(t)).sort(byName))
        const beside = !here && !bare, seats = beside ? [1, 2, 0, 3] : [5, 1, 2, 4, 0, 3], drop = round.filter(t => !t.inside).slice(Math.min(0, seats.length - round.length) || Infinity), cell = round.filter(t => !drop.includes(t)).slice(0, seats.length), left = round.length - cell.length
        // Higher when somebody is below it, but the words of who is on top stay below the headline
        const gap = Math.min(100, (H - 380) / 5), high = here ? here.y - (H < 900 ? 150 : 176) - (cell.length > 5 ? 66 : 0) : 0, c = here ? { x: here.x, y: cell.length > 4 ? Math.min(here.y - 100, Math.max(high, 270)) : high } : beside ? { x: 98, y: H * 0.49 - gap } : { x: W / 2, y: H * 0.45 }
        if (me) put(me, here ? "place" : beside ? "beside" : "middle", c.x, c.y, "in", { r: big, stem: here ? here.y - c.y : 0 })
        cell.forEach((t, i) => {
            const n = seats[i], a = (n * 60 - 90) * Math.PI / 180, far = (big + r) * 0.866 + (t.inside ? 3 : 25), side = beside ? "east" : ["up", "east", "east", "down", "west", "west"][n]
            put(t, (t.inside ? "in " : "near ") + n, c.x + far * Math.cos(a), c.y + far * Math.sin(a), side, { a: n * 60, most: t.inside ? 360 : 176, gap: t.inside ? 20 : 16 })
        })
        if (left > 0) out.crowd = { x: c.x, y: c.y + (seats.slice(0, cell.length).includes(3) ? 152 : 62), text: "and " + left + " more" }

        // ---- without a place: left and right beside the middle, those that are on first. Nobody guesses where they are. Who is in this computer finds its place free when it goes back
        const home = things.filter(t => !t.at && !t.me && !t.small && !/^guest/.test(t.id)).sort((a, b) => b.on - a.on || byName(a, b)), rows = beside ? 5 : Math.min(5, Math.ceil(home.length / 2)), slots = []
        for (let i = 0; i < rows; i++) { if (!beside || i > 2) slots.push([0, i]); slots.push([1, i]) }
        home.slice(0, slots.length).forEach((t, i) => { const [side, row] = slots[i]; if (!t.inside) put(t, "home " + slots[i], side ? W - 48 - r : 48 + r, H * 0.49 + (row - (rows - 1) / 2) * gap, side ? "west" : "east", { most: 200 }) })
        if (home.length > slots.length) out.more = { x: 48, y: H * 0.49 + (rows - 1) / 2 * gap + 44, text: "and " + (home.length - slots.length) + " more" }

        // ---- all others on a stem. Who stands closer than 90 px to another one shares its stem. The stem is as long, and the words are on that side, where they cover nothing
        const groups = []
        for (const t of things.filter(t => t.at && !t.me && !round.includes(t)).sort((a, b) => !!b.small - !!a.small || (b.id === chosen) - (a.id === chosen) || byName(a, b))) { const f = foot(t), g = t.small ? null : groups.find(g => !g.small && g.of.length < 4 && close(g.foot, f)); if (g) g.of.push(t); else groups.push({ foot: f, of: [t], small: !!t.small }) }
        for (const g of groups) {
            const rr = g.small ? 9 : r, most = g.small ? 320 : 200, w = Math.max(...g.of.map(t => Math.min(wide[t.id], most))), high = g.of.length * 50, key = g.of[0].id, seen = g.foot.x > -200 && g.foot.x < W + 200 && g.foot.y > 100 && g.foot.y < H
            const box = ([up, side]) => ({ x: side === "east" ? g.foot.x - rr - 9 : g.foot.x - rr - 16 - w - 7, y: g.foot.y - up - rr - high + 25, w: 2 * rr + 32 + w, h: high })
            const ways = [].concat(...(g.small ? [56, 84, 34, 112] : [90, 120, 150, 185, 220, 64]).map(up => [[up, "east"], [up, "west"]])), last = was[key], pick = !seen ? ways[0] : last && free(box(last)) ? last : ways.find(o => free(box(o))) ?? [last, ...ways].find(o => o && box(o).x > 0 && box(o).x + box(o).w < W) ?? ways[0]; was[key] = pick
            g.of.forEach((t, i) => put(t, "stand " + pick, g.foot.x, g.foot.y - pick[0] - rr - i * 50, pick[1], { r: rr, most, stem: i ? 0 : pick[0] + rr }))
        }
        for (const [name, x, y] of towns) { const f = ground.where(x, y, 0), w = small.advanceWidth(name), b = { x: f.x - w / 2 - 7, y: f.y + 9, w: w + 14, h: 22 }; if (b.y < H - 170 && free(b)) { taken.push(b); out.towns.push({ name: name, x: f.x, y: f.y + 11 }) } }
        return out
    }
    function hit(x, y) { const on = b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h, all = Object.keys(plan.at).filter(id => on(plan.at[id].box) || Math.hypot(x - plan.at[id].x, y - plan.at[id].y) < plan.at[id].r); return all.find(id => known[id]?.inside) ?? all[0] ?? (plan.more && on({ x: plan.more.x - 7, y: plan.more.y - 6, w: 140, h: 32 }) ? "more" : "") }
    // Below the words on top and above the days nothing stands
    function seen(y) { return Math.max(0, Math.min(1, (y - 116) / 24, (height - 130 - y) / 30)) }

    component Corner: Item { width: 14; height: 14; Rectangle { width: parent.width; height: 2; color: Tokens.gold } Rectangle { width: 2; height: parent.height; color: Tokens.gold } }
    component Corners: Item { id: both; property real size: 14; Corner { width: both.size; height: both.size } Corner { width: both.size; height: both.size; anchors { right: parent.right; bottom: parent.bottom } rotation: 180 } }
    component Say: Text { property color tone: Tokens.ink; color: tone; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; font { family: Tokens.face; pixelSize: 15 } }
    component Hexa: Shape {
        id: h
        property real r: s.r; property bool full: true; property color light: Tokens.ink; property color edge: Tokens.soft
        width: 2 * r; height: 1.732 * r; preferredRendererType: Shape.CurveRenderer
        ShapePath { fillColor: h.full ? h.light : Tokens.ground; strokeColor: h.full ? h.light : h.edge; strokeWidth: 1.5; joinStyle: ShapePath.MiterJoin; startX: 0; startY: h.height / 2; PathLine { x: h.r / 2; y: 0 } PathLine { x: 1.5 * h.r; y: 0 } PathLine { x: 2 * h.r; y: h.height / 2 } PathLine { x: 1.5 * h.r; y: h.height } PathLine { x: h.r / 2; y: h.height } PathLine { x: 0; y: h.height / 2 } }
    }

    Repeater { model: s.plan.towns.length; Say { required property int index; readonly property var t: s.plan.towns[index] ?? null; x: (t?.x ?? 0) - width / 2; y: t?.y ?? 0; text: t?.name ?? ""; tone: Tokens.soft; font.pixelSize: 13; Rectangle { z: -1; x: -7; y: -2; width: parent.width + 14; height: 20; color: Tokens.ground } } }
    Repeater {
        model: ScriptModel { values: s.things.map(t => t.id) }
        Item {
            id: k
            required property string modelData; readonly property var t: s.known[modelData] ?? null; readonly property var p: s.plan.at[modelData] ?? null
            readonly property bool inside: !!t?.inside; readonly property bool on: s.chosen === modelData
            // A stem runs behind the words of others. From one place to another it glides, 260 ms. Somebody new comes from outside
            property var was: null; property real ox: 0; property real oy: 0
            onPChanged: {
                if (p && s.lives && (was ? was.role !== p.role : inside)) { ox = was ? was.x + ox - p.x : Math.cos((p.a - 90) * Math.PI / 180) * 160; oy = was ? was.y + oy - p.y : Math.sin((p.a - 90) * Math.PI / 180) * 160; glide.restart() }
                was = p
            }
            ParallelAnimation { id: glide; NumberAnimation { target: k; property: "ox"; to: 0; duration: 260; easing.type: Easing.OutCubic } NumberAnimation { target: k; property: "oy"; to: 0; duration: 260; easing.type: Easing.OutCubic } }
            visible: p !== null && opacity > 0; x: (p?.x ?? 0) + ox; y: (p?.y ?? 0) + oy; z: inside ? 2 : t?.small ? 1 : p?.stem > 0 ? -1 : 0; opacity: s.seen(y)
            // What does not fit the typed words goes dark, but never see-through: streets would run through its name
            function tone(c) { return t?.dim ? Qt.darker(c, 2.6) : c }
            // Behind the words, and up to the middle of the hexagon: no street and no column between the two
            Rectangle { readonly property bool beside: said.side === "east" || said.side === "west"; visible: said.visible; x: said.side === "east" ? 0 : said.x - 7; y: said.y - 2; width: (beside ? k.p?.off ?? 0 : 7) + said.width + 7; height: 43; color: Tokens.ground }
            Rectangle { visible: k.p?.stem > 0; x: -0.5; width: 1; height: Math.min(k.p?.stem ?? 0, s.height - 144 - k.y); color: k.tone(k.t?.me ? Tokens.soft : "#6b6a74") }
            Rectangle { readonly property real w: k.t?.me ? 8 : 6; visible: k.p?.stem > 0 && k.y + k.p.stem < s.height - 144; x: -w / 2; y: (k.p?.stem ?? 0) - 1; width: w; height: 2; color: k.tone(k.t?.me ? Tokens.ink : Tokens.soft) }
            Hexa { r: k.p?.r ?? s.r; x: -r; y: -height / 2; full: !!k.t?.on; light: k.tone(Tokens.ink); edge: k.tone(Tokens.soft) }
            Say { visible: !!k.t?.me; anchors.centerIn: parent; text: "This\ncomputer"; maximumLineCount: 2; tone: Tokens.ground; lineHeight: 0.95; horizontalAlignment: Text.AlignHCenter; font.weight: 500 }
            // The side on which somebody from outside touches this computer
            Rectangle { visible: k.inside; readonly property real a: ((k.p?.a ?? 0) - 90) * Math.PI / 180; width: 46; height: 5; color: Tokens.gold; x: -Math.cos(a) * 21 - 23; y: -Math.sin(a) * 21 - 2.5; rotation: k.p?.a ?? 0 }
            Corners { visible: k.on; readonly property real r: (k.p?.r ?? s.r) - (k.t?.me ? 9 : 0); x: -r - 9; y: -r * 0.87 - 9; width: 2 * r + 18; height: 1.74 * r + 18 }
            Item {
                id: said
                visible: !k.t?.me; readonly property string side: k.p?.side ?? "east"; width: k.p?.w ?? 0; height: 39
                x: side === "east" ? k.p?.off ?? 0 : side === "west" ? -(k.p?.off ?? 0) - width : -width / 2; y: side === "up" ? -(k.p?.r ?? 0) - 52 : side === "down" ? (k.p?.r ?? 0) + 8 : -20
                component Row_: Say { width: parent.width; horizontalAlignment: parent.side === "west" ? Text.AlignRight : parent.side === "east" ? Text.AlignLeft : Text.AlignHCenter }
                Row_ { text: k.t?.name ?? ""; tone: k.tone(k.t?.on ? Tokens.ink : Tokens.soft) } Row_ { y: 20; text: k.t?.note ?? ""; tone: k.tone(k.inside ? Tokens.gold : Tokens.faint); font.pixelSize: 13 }
            }
            Accessible.role: Accessible.Button; Accessible.selectable: true; Accessible.selected: on; Accessible.name: [t?.name, t?.note].filter(Boolean).join(", "); Accessible.onPressAction: s.pressed(modelData)
        }
    }
    signal pressed(id: string)
    component More: Item { id: m; property var p; visible: !!p; x: p?.x ?? 0; y: p?.y ?? 0; Rectangle { x: more.x - 7; y: -3; width: more.width + 14; height: more.height + 6; color: Tokens.ground } property bool middle: false; property alias words: more; Say { id: more; x: m.middle ? -width / 2 : 0; text: m.p?.text ?? ""; tone: Tokens.soft; font.pixelSize: 13 } }
    More { p: s.plan.crowd; middle: true; opacity: s.seen(y) }
    More { p: s.plan.more; Corners { visible: s.chosen === "more"; x: -12; y: -9; width: parent.words.width + 24; height: 36 } }
}
