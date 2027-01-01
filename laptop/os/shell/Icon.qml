import QtQuick
import QtQuick.Shapes

// The signs of the islands, drawn with one line of 1.6 on 18 by 18
Shape {
    id: i
    property string name; property color tone: Tokens.soft; property real size: 18
    readonly property var all: ({
        wifi: "M2 7.2a10.5 10.5 0 0 1 14 0M4.7 10.3a6.4 6.4 0 0 1 8.6 0M9 13.6h.01", bluetooth: "M5.5 5.6 12.3 12 9 15V3l3.3 3L5.5 12.4",
        cup: "M3 6.5h9.5v4.6a3.6 3.6 0 0 1-3.6 3.6H6.6A3.6 3.6 0 0 1 3 11.1zM12.5 8h1.2a1.7 1.7 0 0 1 0 3.5h-1.2M5.8 1.9v1.9M9.2 1.9v1.9", gauge: "M3.2 13.4a7 7 0 1 1 11.6 0M9 10.4l3-3.6",
        moon: "M14.8 10.6A6.3 6.3 0 1 1 7.4 3.2a5 5 0 0 0 7.4 7.4z", sun: "M5.9 9a3.1 3.1 0 1 0 6.2 0a3.1 3.1 0 1 0-6.2 0M9 1.8v1.6M9 14.6v1.6M1.8 9h1.6M14.6 9h1.6M3.9 3.9 5 5M13 13l1.1 1.1M14.1 3.9 13 5M5 13l-1.1 1.1",
        close: "M5 5l8 8M13 5l-8 8", wide: "M2.5 9h13M5 6 2.5 9 5 12M13 6l2.5 3L13 12", beside: "M4.5 4h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM9 4v10", sound: "M3 7v4h2.5L9 14V4L5.5 7zM12 6.6a3.4 3.4 0 0 1 0 4.8",
        camera: "M3.5 5h7a1.8 1.8 0 0 1 1.8 1.8v4.4a1.8 1.8 0 0 1-1.8 1.8h-7a1.8 1.8 0 0 1-1.8-1.8V6.8A1.8 1.8 0 0 1 3.5 5zM12.4 8l3.9-2.2v6.4L12.4 10", nocamera: "M3.5 5h7a1.8 1.8 0 0 1 1.8 1.8v4.4a1.8 1.8 0 0 1-1.8 1.8h-7a1.8 1.8 0 0 1-1.8-1.8V6.8A1.8 1.8 0 0 1 3.5 5zM12.4 8l3.9-2.2v6.4L12.4 10M2.6 2.4l12.8 13.2",
        mic: "M9 2.2a2.3 2.3 0 0 1 2.3 2.3v4a2.3 2.3 0 0 1-4.6 0v-4A2.3 2.3 0 0 1 9 2.2zM4.3 8.4a4.7 4.7 0 0 0 9.4 0M9 13.1v2.7", nomic: "M9 2.2a2.3 2.3 0 0 1 2.3 2.3v4a2.3 2.3 0 0 1-4.6 0v-4A2.3 2.3 0 0 1 9 2.2zM4.3 8.4a4.7 4.7 0 0 0 9.4 0M9 13.1v2.7M2.6 2.4l12.8 13.2",
        muted: "M3 7v4h2.5L9 14V4L5.5 7zM12 7l4 4M16 7l-4 4", next: "M4 4.5 11 9l-7 4.5zM13.6 4.5v9", back: "M14 4.5 7 9l7 4.5zM4.4 4.5v9", play: "M5.5 3.8 14 9l-8.5 5.2z", pause: "M6.2 4v10M11.8 4v10",
        left: "M11 4 6 9l5 5", right: "M7 4l5 5-5 5", bell: "M4.5 12.5V8a4.5 4.5 0 0 1 9 0v4.5M3 12.5h12M7.6 15h2.8", plus: "M9 3.5v11M3.5 9h11", afar: "M3 3h5v5H3zM10 3h5v5h-5zM3 10h5v5H3zM10 10h5v5h-5z", note: "M6.5 13.5V4l8-1.5V12M6.5 13.5a2 2 0 1 1-4 0a2 2 0 1 1 4 0M14.5 12a2 2 0 1 1-4 0a2 2 0 1 1 4 0" })
    width: size; height: size; preferredRendererType: Shape.CurveRenderer
    ShapePath { strokeColor: i.tone; strokeWidth: 1.6; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; scale: Qt.size(i.size / 18, i.size / 18); PathSvg { path: i.all[i.name] ?? "" } }
}
