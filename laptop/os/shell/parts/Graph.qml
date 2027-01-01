import QtQuick
import QtQuick.Shapes
import ".."

// A line through [x, y], both 0 to 1. Where y is null there is a gap, never a 0
Item {
    id: g
    property var points: []; property real weight: 1.6; property color color: Tokens.gold; property bool end: true
    readonly property var last: { for (let i = points.length - 1; i >= 0; i--) if (points[i][1] !== null) return points[i]; return null }
    function at(p) { return (p[0] * width).toFixed(1) + " " + (3 + (1 - p[1]) * (height - 6)).toFixed(1) }
    Shape {
        anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: g.color; strokeWidth: g.weight; fillColor: "transparent"; joinStyle: ShapePath.RoundJoin; capStyle: ShapePath.RoundCap
            PathSvg { path: { let s = "", on = false; for (const p of g.points) { if (p[1] === null) { on = false; continue } s += (on ? "L" : "M") + g.at(p); on = true } return s || "M0 0" } }
        }
    }
    Rectangle { visible: g.points.length < 2; y: g.height - 2; width: g.width; height: 1; color: Tokens.edge }       // it has only begun
    // Where it is now, in the shape from the middle of Astrid's mark
    Rectangle { visible: g.end && g.last !== null; width: 6; height: 6; rotation: 45; antialiasing: true; color: g.color; x: (g.last?.[0] ?? 0) * g.width - 3; y: (1 - (g.last?.[1] ?? 0)) * (g.height - 6) }
}
