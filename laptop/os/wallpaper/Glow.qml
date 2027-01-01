import QtQuick

// What one sees through glass: four soft fields of light, in the colors of the thing that hangs there. It stands still
ShaderEffect {
    id: g
    property var thing: null; property bool day: false; property real there: 1; blending: false
    readonly property var all: thing?.glow ?? ["#4a5a44", "#3d5a6c", "#6e5a48", "#7a5a2c"]; readonly property int seed: (thing?.seed ?? 7) % 9973
    function tone(i) { const c = Qt.color(all[i % all.length]), h = Math.max(0, c.hsvHue); return day ? Qt.hsva(h, Math.min(.3, c.hsvSaturation * .5), .96, 1) : Qt.hsva(h, Math.min(.48, c.hsvSaturation), [.25, .31, .25, .37][i], 1) }
    function rolled(i) { const v = Math.sin(seed * 12.9898 + i * 78.233) * 43758.5453; return v - Math.floor(v) }        // the same place for the same thing
    function spot(i) { const p = [[.16, .2], [.78, .16], [.3, .88], [.94, .72]][i]; return Qt.vector4d(p[0] + (rolled(i) - .5) * .22, p[1] + (rolled(i + 9) - .5) * .22, .34 + rolled(i + 5) * .14, 0) }
    component Fade: Behavior { ColorAnimation { duration: 1800; easing.type: Easing.InOutSine } }
    property color ground: day ? "#dfe4ec" : "#0b0c10"; property real wide: width / Math.max(1, height)
    property color c1: tone(0); Fade on c1 { } property color c2: tone(1); Fade on c2 { } property color c3: tone(2); Fade on c3 { } property color c4: tone(3); Fade on c4 { }
    property vector4d p1: spot(0); property vector4d p2: spot(1); property vector4d p3: spot(2); property vector4d p4: spot(3)
    fragmentShader: "shaders/glow.frag.qsb"; onLogChanged: if (log) console.warn(log)
}
