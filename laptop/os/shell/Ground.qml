import QtQuick
import Quickshell

// The ground of the world: streets, ways, and a column wherever something was heard. Three numbers move it: which place stands at `mid`, and how many metres one pixel has; how far it leans follows from that.
// Two shaders draw it (shaders/, how they are made stands in check-world). What they read comes as small pictures: from the store as it is, and from here for lines and points of our own. parts/Points.qml draws with it too
Item {
    id: g
    property real px: 0; property real py: 0; property real mpp: 3.4; property bool flat: false        // metres, x to the east and y to the south
    property point mid: Qt.point(width / 2, height * 0.53)
    property vector4d ends: Qt.vector4d(130, 210, height - 230, height - 130)        // it comes out of the ground below the words, and goes back into it above the days
    readonly property real tilt: flat ? 0 : lean(mpp)
    // Near .98, at the height of the first picture .72, from far above 0
    function lean(mpp) { return Math.max(0, Math.min(0.98, 1 - 0.16 * Math.log2(mpp))) }
    // From above a column has no height, or its sides would lie on its top: how much of it is left, as in comb.vert
    function lift(tilt) { const t = Math.max(0, Math.min(1, (tilt - 0.25) / 0.35)); return t * t * (3 - 2 * t) }

    // Where a point of the ground is on the screen: the same sum as in the shaders, also for a view that is not there yet. size: how large a thing there is, 1 in the middle
    function where(x, y, z, view) {
        const s = view ?? { x: px, y: py, mpp, tilt }, gx = x - s.x, gy = y - s.y, h = z * lift(s.tilt), f = 1500 * s.mpp, sin = Math.sin(s.tilt), cos = Math.cos(s.tilt), size = f / Math.max(f - gy * sin - h * cos, f * 0.12)
        return { x: mid.x + gx * size / s.mpp, y: mid.y + (gy * cos - h * sin) * size / s.mpp, size }
    }
    function under(sx, sy, view) {
        const s = view ?? { x: px, y: py, mpp, tilt }, X = (sx - mid.x) * s.mpp, Y = (sy - mid.y) * s.mpp, f = 1500 * s.mpp, sin = Math.sin(s.tilt), y = Y * f / Math.max(f * 0.05, f * Math.cos(s.tilt) + Y * sin)
        return { x: s.x + X * (f - y * sin) / f, y: s.y + y }
    }

    // ---- what lies there. A new ground comes in while the old one goes, 120 ms, once both of its pictures are ready
    property var lies: [null, null]; property int front: 0; property real come: 1; property int waits: -1
    signal came()
    function take(m) { const back = 1 - front; if (fade.running) fade.complete(); waits = back; lies = lies.map((l, i) => i === back ? m : l); Qt.callLater(ready) }
    function ready() { if (waits < 0 || [cells, streets].some(r => r.itemAt(waits).busy)) return; front = waits; waits = -1; if (lies[1 - front]) fade.restart(); g.came() }
    NumberAnimation { id: fade; target: g; property: "come"; from: 0; to: 1; duration: 120; onFinished: g.lies = g.lies.map((l, i) => i === g.front ? l : null) }

    // Lines of our own, [[x, y], …] each: Qt reads a picture written as numbers, so none has to be packed. What does not fit into 16 bits is told in steps of 5, 25, … metres
    property var lines: []; property color tint: Tokens.ink; property real least: 1
    readonly property var drawn: {
        const all = lines.filter(l => l.length > 1); if (!all.length) return null
        let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; for (const l of all) for (const p of l) { a = Math.min(a, p[0]); c = Math.max(c, p[0]); b = Math.min(b, p[1]); d = Math.max(d, p[1]) }
        const x = (a + c) / 2, y = (b + d) / 2, unit = 5 ** Math.max(0, Math.ceil(Math.log(Math.max(c - a, d - b) / 65000) / Math.log(5))), n = [], step = Math.ceil(all.reduce((s, l) => s + l.length, 0) / 7900)
        for (const l of all) for (let i = 0, last = l.length - 1; i < last; i += step) { const p = l[i], q = l[Math.min(last, i + step)]; n.push(...two((p[0] - x) / unit), ...two((p[1] - y) / unit), ...two((q[0] - x) / unit), ...two((q[1] - y) / unit), 0) }
        return { png: numbers(n, 300), n: n.length / 9, unit, x, y }
    }
    function two(v) { const n = Math.max(0, Math.min(65535, Math.round(v) + 32768)); return [n >> 8, n & 255] }
    function numbers(n, wide) { const rows = Math.ceil(n.length / (wide * 9)); return "data:image/x-portable-pixmap,P3 " + wide * 3 + " " + rows + " 255 " + n.concat(Array(rows * wide * 9 - n.length).fill(0)).join(" ") }
    // Points as columns that are flat: [[x, y, how bright]], `unit` metres for each of the 44 steps of a cell
    function points(l, unit) { const n = []; for (const [x, y, b] of l) n.push(...two((x - px) / unit), ...two((y - py) / unit), 8, Math.round(255 * b), 0, 0, 0); take({ cells: numbers(n, 80), n: l.length, m: 0, unit, mid: [px, py] }) }

    // ---- which column stands under a press: what is drawn last lies in front. Its place and height are read back out of the picture
    function column(sx, sy) {
        const m = lies[front], pic = cells.itemAt(front).picture; if (!m?.n || pic.status !== Image.Ready) return null
        const wide = 240, c = canvas.getContext("2d"), z = 1 / canvas.dpr; c.setTransform(z, 0, 0, z, 0, 0); c.drawImage(pic, 0, 0)
        const b = c.getImageData(0, 0, wide, Math.ceil(m.n / 80)).data, unit = unitOf(m), view = { x: (px - m.mid[0]) / unit, y: (py - m.mid[1]) / unit, mpp: mpp / unit, tilt }
        for (let i = m.n - 1; i >= 0; i--) {
            const k = (Math.floor(i / 80) * wide + i % 80 * 3) * 4, x = b[k] * 256 + b[k + 1] - 32768, y = b[k + 2] * 256 + b[k + 4] - 32768, top = where(x, y, b[k + 5] * 1.5, view), foot = where(x, y, 0, view), r = 44 * top.size / view.mpp, half = r * 0.87 * Math.cos(tilt), dx = Math.abs(sx - top.x)
            if (dx < r && sy > top.y - half * Math.min(1, (r - dx) / r * 2) && sy < foot.y + half * Math.min(1, (r - dx) / r * 2)) return { level: m.level, at: [Math.round(m.mid[0] + x * unit), Math.round(m.mid[1] + y * unit)], high: b[k + 5] * 1.5 * unit }
        }
        return null
    }
    Canvas { id: canvas; readonly property real dpr: QsWindow.window?.devicePixelRatio ?? 1; visible: false; width: 240; height: 40; renderTarget: Canvas.Image; renderStrategy: Canvas.Immediate }
    function unitOf(m) { return m?.unit ?? 5 ** (m?.level ?? 0) }

    component Pic: Image { visible: false; smooth: false; onStatusChanged: g.ready() }
    // Places are told in steps from the middle of what was asked for, so one step is one metre for the shader
    component Drawn: ShaderEffect {
        property var m: null; property alias source: pic.source; property alias picture: pic; readonly property bool busy: pic.status === Image.Loading; property real unit: g.unitOf(m)
        property real count: 1; property real wide: 80; property int each: 4
        property var data: Pic { id: pic }
        property real mpp: g.mpp / unit; property real tilt: g.tilt; property point at: Qt.point((g.px - (m?.mid[0] ?? 0)) / unit, (g.py - (m?.mid[1] ?? 0)) / unit); property point mid: g.mid; property vector4d ends: g.ends
        property color plain: Tokens.ground; property color few: Tokens.edge; property color much: Tokens.ink        // where nothing is, a column with little in it, and one with much
        anchors.fill: parent; visible: count > 0 && pic.status === Image.Ready && opacity > 0; mesh: GridMesh { resolution: Qt.size(Math.max(1, count) * each - 1, 1) }
        onLogChanged: if (log) console.warn(log)
    }
    component Line: Drawn { property real least: 0.55; property color tint: Qt.alpha(Tokens.faint, .4); wide: 300; vertexShader: "shaders/way.vert.qsb"; fragmentShader: "shaders/way.frag.qsb" }
    function png(s) { return s ? (s.startsWith("data:") ? "" : "data:image/png;base64,") + s : "" }
    function there(i) { return i === front ? come : lies[i] && fade.running ? 1 - come : 0 }
    Repeater { id: streets; model: 2; Line { required property int index; m: g.lies[index]; count: m?.m ?? 0; source: count ? g.png(m.streets) : ""; opacity: g.there(index) } }
    Line { m: g.drawn ? { mid: [g.drawn.x, g.drawn.y] } : null; unit: g.drawn?.unit ?? 1; count: g.drawn?.n ?? 0; source: g.drawn?.png ?? ""; tint: g.tint; least: g.least }
    Repeater { id: cells; model: 2; Drawn { required property int index; m: g.lies[index]; each: 10; count: m?.n ?? 0; blending: opacity < 1; readonly property real last: blending ? 0 : count - 1; source: count ? g.png(m.cells) : ""; opacity: g.there(index); vertexShader: "shaders/comb.vert.qsb"; fragmentShader: "shaders/comb.frag.qsb" } }
}
