import QtQuick
import QtQuick.Shapes

// Astrid's mark. `lit`: she is working, or something needs you
Shape {
    property bool lit: false
    implicitWidth: 44; implicitHeight: 20; preferredRendererType: Shape.CurveRenderer
    ShapePath { strokeColor: Tokens.ink; strokeWidth: 2.6; fillColor: "transparent"; PathAngleArc { centerX: 11; centerY: 10; radiusX: 7.5; radiusY: 7.5; sweepAngle: 360 } }
    ShapePath { strokeColor: lit ? Tokens.gold : Tokens.faint; strokeWidth: 2.6; fillColor: "transparent"; joinStyle: ShapePath.MiterJoin; PathSvg { path: "M27 2.8h11l4.2 7.2-4.2 7.2H27L22.8 10z" } }
    ShapePath { strokeWidth: -1; fillColor: Tokens.gold; PathSvg { path: "M20 5.5 24.5 10 20 14.5 15.5 10z" } }
}
