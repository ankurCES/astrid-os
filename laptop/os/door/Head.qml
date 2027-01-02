import QtQuick
import QtQuick.Shapes

// The diamond of Astrid's sign. When somebody is looked for it falls apart into small tiles, and they become a head that is nobody's, seen from above and then from the front, and as soon as there is one the face in front of the camera: in many colors while it is looked at, green when it is the right one, red when it is not.
// Without a graphics chip there is the diamond alone. Nothing here decides anything, and nothing waits for it
Item {
    id: h
    property string way: "rest"        // rest, look, yes, no
    property bool busy: false          // a password is being checked: the diamond turns faster
    property var live: null            // {pic, at}: one look of the camera (face/faced.py): 128 x 152 points of light, and where eyes, nose and mouth are in them
    property bool day: false; property bool still: false        // still: nobody is there, so nothing moves
    property color gold: "#e2bd6c"; readonly property color metal: day ? "#c4942a" : gold; property real gem: 62; Behavior on gem { NumberAnimation { duration: 220; easing.type: Easing.OutQuad } } property real t: 0
    readonly property bool open: form > 0
    property real form: way === "rest" ? 0 : 1; Behavior on form { NumberAnimation { duration: h.way === "rest" ? 420 : 1050; easing.type: h.way === "rest" ? Easing.InQuad : Easing.OutSine } }
    property real yes: way === "yes" ? 1 : 0; Behavior on yes { NumberAnimation { duration: h.way === "yes" ? 380 : h.way === "rest" ? 420 : 0 } }
    property real no: way === "no" ? 1 : 0; Behavior on no { NumberAnimation { duration: h.way === "no" ? 520 : h.way === "rest" ? 420 : 0 } }
    property real real: way !== "rest" && live ? 1 : 0; Behavior on real { NumberAnimation { duration: 450 } }
    property real swing: 0
    // the camera comes from above to the front of the head while it looks. since: when it was there, so that the line of light begins anew
    property real round: 0; property real since: 0; NumberAnimation on round { id: fly; running: false; from: 0; to: 1; duration: 2300; easing.type: Easing.InOutSine; onFinished: h.since = h.t }
    onOpenChanged: if (open) { round = 0; fly.restart() }

    // two pictures, so that one melts into the next
    property bool second: false; property real fresh: 0; property var at: usual; readonly property var usual: [.375, .40, .625, .40, .5, .5425, .5, .645]; property var was: usual; property var goes: usual
    onLiveChanged: { if (!live) return; second = !second; (second ? two : one).source = live.pic; was = at; goes = live.at; step.restart() }
    onWayChanged: if (way === "rest") { live = null; goes = was = at }
    NumberAnimation { id: step; target: h; property: "fresh"; from: 0; to: 1; duration: 140 }
    onFreshChanged: at = was.map((v, i) => v + (goes[i] - v) * fresh)
    Image { id: one; visible: false; smooth: false; cache: false; asynchronous: false } Image { id: two; visible: false; smooth: false; cache: false; asynchronous: false } Image { id: nobody; source: "head.png"; visible: false; smooth: false }

    // 30 steps a second are enough for what floats
    Timer { interval: h.open ? 16 : 33; repeat: true; running: h.visible && !h.still; property real last; onRunningChanged: last = Date.now(); onTriggered: { const n = Date.now(), d = Math.min(.1, (n - last) / 1000); last = n; h.t += d; h.swing = (h.swing + d * (h.busy ? 160 : 9)) % 90 } }

    // the mild light behind it
    Shape {
        id: shine; readonly property color warm: h.day ? "#f2c64a" : h.gold; anchors.centerIn: parent; width: h.height * 1.5; height: width; opacity: (h.day ? .5 : .55) * (.5 + .5 * h.form) * (1 + .25 * h.form * Math.sin(h.t * 3.9)) * (1 - Math.max(h.yes, h.no) * .5)
        ShapePath { strokeWidth: -1; fillGradient: RadialGradient { centerX: shine.width / 2; centerY: shine.width / 2; focalX: centerX; focalY: centerY; centerRadius: shine.width / 2 * (.42 + .5 * h.form); GradientStop { position: 0; color: Qt.alpha(shine.warm, .34) } GradientStop { position: .35; color: Qt.alpha(shine.warm, .13) } GradientStop { position: .7; color: Qt.alpha(shine.warm, .025) } GradientStop { position: 1; color: Qt.alpha(shine.warm, 0) } } PathRectangle { width: shine.width; height: shine.width } }
    }

    Repeater { model: 2; ShaderEffect {        // a mesh has 65,536 corners at most, and a tile takes six
        required property int index; property real from: index * 9728
        anchors.fill: parent; visible: h.open; mesh: GridMesh { resolution: Qt.size(9728 * 3 - 1, 1) }
        property var a: h.second ? one : two; property var b: h.second ? two : one; property var head: nobody; property real way: h.round; property real pad: h.since; property real t: h.t; property real form: h.form; property real real: h.real; property real fresh: h.fresh; property real yes: h.yes; property real no: h.no; property real light: h.day ? 1 : 0; property real gem: h.gem
        property size size: Qt.size(width, height); property point mid: Qt.point(width / 2, height / 2); property vector4d eyes: Qt.vector4d(h.at[0], h.at[1], h.at[2], h.at[3]); property vector4d low: Qt.vector4d(h.at[4], h.at[5], h.at[6], h.at[7])
        vertexShader: "shaders/tiles.vert.qsb"; fragmentShader: "shaders/tiles.frag.qsb"; onLogChanged: if (log) console.warn(log)
    } }

    // The diamond: four sides of a crystal that turns slowly. From the front it is the one in the sign
    Shape {
        id: gem
        readonly property real a: (h.swing - 45) * Math.PI / 180; readonly property real r: h.gem; readonly property real lean: .13
        readonly property var front: [r + r * Math.sin(a), r + r * lean * Math.cos(a)]; readonly property var west: [r - r * Math.cos(a), r + r * lean * Math.sin(a)]; readonly property var east: [r + r * Math.cos(a), r - r * lean * Math.sin(a)]
        function tone(turned, up) { const l = Math.max(0, Math.cos(turned + .62)), v = up ? .80 + .38 * l : .50 + .36 * l; return v < 1 ? Qt.darker(h.metal, 1 / v) : Qt.tint(h.metal, Qt.rgba(1, 1, 1, (v - 1) * (h.day ? .5 : 1.6))) }
        anchors.horizontalCenter: parent.horizontalCenter; y: parent.height / 2 - r + 7 * Math.sin(h.t * 1.15) * (1 - h.form); width: r * 2; height: r * 2; preferredRendererType: Shape.CurveRenderer
        opacity: 1 - Math.min(1, h.form * 7); visible: opacity > 0
        component Side: ShapePath { property var p; property var q; property real tip; strokeWidth: .6; strokeColor: fillColor; joinStyle: ShapePath.BevelJoin; startX: gem.r; startY: tip; PathLine { x: p[0]; y: p[1] } PathLine { x: q[0]; y: q[1] } PathLine { x: gem.r; y: tip } }
        Side { p: gem.west; q: gem.front; tip: 0; fillColor: gem.tone(gem.a - Math.PI / 4, true) }
        Side { p: gem.front; q: gem.east; tip: 0; fillColor: gem.tone(gem.a + Math.PI / 4, true) }
        Side { p: gem.west; q: gem.front; tip: gem.r * 2; fillColor: gem.tone(gem.a - Math.PI / 4, false) }
        Side { p: gem.front; q: gem.east; tip: gem.r * 2; fillColor: gem.tone(gem.a + Math.PI / 4, false) }
    }
}
