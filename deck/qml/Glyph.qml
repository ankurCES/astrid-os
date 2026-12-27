import QtQuick
import QtQuick.Shapes

// One line drawing per program, on a grid of 24 by 24. Drawn here, so that they look like one hand made them.
Item {
    id: g; property string name: ""; property color tint: "white"; property real size: 40; width: size; height: size
    readonly property var lines: ({
        astrid: "M12 2 L21 12 L12 22 L3 12 Z M12 8 L15.6 12 L12 16 L8.4 12 Z", newflare: "M12 2.5 V8 M12 16 V21.5 M2.5 12 H8 M16 12 H21.5 M5.4 5.4 L8.6 8.6 M15.4 15.4 L18.6 18.6 M18.6 5.4 L15.4 8.6 M8.6 15.4 L5.4 18.6", web: "M12 3 A9 9 0 1 1 11.99 3 M3 12 H21 M12 3 C7 8 7 16 12 21 M12 3 C17 8 17 16 12 21", terminal: "M2.5 4 H21.5 V20 H2.5 Z M6 9 L9.5 12 L6 15 M12 15.5 H17.5",
        files: "M2.5 19.5 V5 H9.5 L12 8 H21.5 V19.5 Z M2.5 11.5 H21.5", notes: "M5 3 H15 L19 7 V21 H5 Z M15 3 V7 H19 M8.5 11.5 H15.5 M8.5 15.5 H13", code: "M8 6 L2.5 12 L8 18 M16 6 L21.5 12 L16 18 M13.8 4 L10.2 20", machines: "M3 3.5 H21 V10 H3 Z M3 14 H21 V20.5 H3 Z M6.5 6.75 H7.5 M6.5 17.25 H7.5 M12 6.75 H17.5 M12 17.25 H17.5",
        drive: "M4 21 L9.5 3 M20 21 L14.5 3 M12 4 V7 M12 10.5 V13.5 M12 17 V20.5", wifi: "M2.5 9.5 C8 4 16 4 21.5 9.5 M6 13.2 C9.4 9.8 14.6 9.8 18 13.2 M12 16.2 L14 18.3 L12 20.4 L10 18.3 Z", bluetooth: "M6.5 7.5 L17 16.5 L12 21 V3 L17 7.5 L6.5 16.5", sky: "M12 9 L15 12 L12 15 L9 12 Z M8 8 L4.5 4.5 L2.5 8.5 L6.5 10.5 M16 16 L19.5 19.5 L21.5 15.5 L17.5 13.5 M15 4 C18 4.5 19.5 6 20 9 M4 15 C4.5 18 6 19.5 9 20",
        mail: "M2.5 5 H21.5 V19 H2.5 Z M2.5 5.5 L12 13 L21.5 5.5", music: "M6.3 15.4 L9 18.1 L6.3 20.8 L3.6 18.1 Z M17.3 13.4 L20 16.1 L17.3 18.8 L14.6 16.1 Z M9 18.1 V6 L20 3.5 V16.1", videos: "M2.5 5 H21.5 V19 H2.5 Z M10 9 L15 12 L10 15 Z", remote: "M2.5 4 H21.5 V16.5 H2.5 Z M8 20.5 H16 M12 16.5 V20.5 M9.5 7.5 L14.5 10 L12.2 10.8 L11.4 13 Z",
        map: "M3 6 L9 3.5 L15 6 L21 3.5 V18 L15 20.5 L9 18 L3 20.5 Z M9 3.5 V18 M15 6 V20.5", timeline: "M3 21 H21 M5.5 21 V14 M9.8 21 V8.5 M14.2 21 V11.5 M18.5 21 V4", capture: "M2.5 12 H6 L8.5 5 L12 19 L15.5 8 L17.5 12 H21.5", join: "M6 11 H18 V20.5 H6 Z M8.5 11 V7.5 C8.5 2.8 15.5 2.8 15.5 7.5 V11 M12 14.5 V17" })
    Shape { width: 24; height: 24; scale: g.size / 24; transformOrigin: Item.TopLeft; preferredRendererType: Shape.CurveRenderer; ShapePath { strokeColor: g.tint; strokeWidth: 1.35; fillColor: "transparent"; joinStyle: ShapePath.MiterJoin; capStyle: ShapePath.FlatCap; PathSvg { path: g.lines[g.name] || "" } } }
}
