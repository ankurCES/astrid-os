import QtQuick
import Flat

// The world as a flat map (flat.py): sheets of coloured triangles in metres, turned and scaled as a whole. Names, pictures and words lie on top and stay upright.
Item {
    id: map; clip: true
    readonly property vector3d eye: deck.eye; readonly property real mid: height * deck.mid; readonly property real k: height / Math.max(eye.y, 1); readonly property real a: deck.spin * Math.PI / 180; readonly property real sin: Math.sin(a); readonly property real cos: Math.cos(a)
    function mapFrom3DScene(p) { const x = p.x - eye.x, z = p.z - eye.z; return Qt.vector3d(width / 2 + (x * cos + z * sin) * k, mid + (z * cos - x * sin) * k, 1) }
    function mapTo3DScene(p) { const x = (p.x - width / 2) / k, y = (p.y - mid) / k; return Qt.vector3d(eye.x + x * cos - y * sin, eye.y * (1 - p.z / 1000), eye.z + x * sin + y * cos) }
    Rectangle { anchors.fill: parent; color: "#090b10" }
    Item { x: map.width / 2; y: map.mid; rotation: -deck.spin; scale: map.k; transformOrigin: Item.TopLeft
        Item { x: -eye.x; y: -eye.z
            Paint { Component.onCompleted: deck.hang(this, "ground") }
            Paint { Component.onCompleted: deck.hang(this, "streets") }
            Paint { Component.onCompleted: deck.hang(this, "finds") } } }

    Repeater { model: deck.sights // photographs, small, where they were taken, and the words heard most at a place
        Item { id: sight; required property var modelData; readonly property vector3d p: map.mapFrom3DScene(Qt.vector3d(modelData.x, 0, modelData.z)); x: p.x; y: p.y
            Column { visible: sight.modelData.kind === "words"; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 14 * root.u }
                Repeater { model: sight.modelData.kind === "words" ? sight.modelData.words : []; Text { required property var modelData; anchors.horizontalCenter: parent.horizontalCenter; textFormat: Text.PlainText; text: modelData.text; color: root.themes[modelData.theme] || root.mist; font.family: root.face; font.weight: Font.DemiBold; font.pixelSize: 15 * root.u; style: Text.Outline; styleColor: "#c0000000" } } }
            Rectangle { visible: sight.modelData.kind === "photo"; anchors.centerIn: parent; width: 76 * root.u; height: 58 * root.u; color: "#0c0d10"; border.color: root.mist
                Image { anchors { fill: parent; margins: 2 } source: sight.modelData.kind === "photo" && !deck.status.hidden ? sight.modelData.url : ""; asynchronous: true; sourceSize.width: 150; fillMode: Image.PreserveAspectCrop }
                Label { visible: !sight.modelData.url || deck.status.hidden; anchors.centerIn: parent; text: "Photo"; color: root.fog } } } }

    Item { visible: !deck.empty; readonly property vector3d p: map.mapFrom3DScene(deck.here); x: p.x; y: p.y; rotation: deck.course - deck.spin // you
        Rectangle { id: pulse; anchors.centerIn: parent; width: 46 * root.u; height: width; radius: width / 2; color: "transparent"; border.color: root.signal; border.width: 1.4; antialiasing: true
            ParallelAnimation on opacity { running: deck.status.playing === true && stage.visible; alwaysRunToEnd: true; loops: Animation.Infinite; NumberAnimation { target: pulse; property: "opacity"; from: 0.9; to: 0; duration: 2200 } NumberAnimation { target: pulse; property: "scale"; from: 0.5; to: 1.7; duration: 2200; easing.type: Easing.OutCubic } } }
        Rectangle { anchors.centerIn: parent; width: 26 * root.u; height: width; radius: width / 2; color: "#e6090b10"; border.color: root.paper; border.width: 1.8; antialiasing: true }
        Rectangle { x: -1.5 * root.u; y: -20 * root.u; width: 3 * root.u; height: 9 * root.u; color: root.paper; antialiasing: true }
        Rectangle { anchors.centerIn: parent; width: 9 * root.u; height: width; radius: width / 2; color: root.signal; antialiasing: true } }
}
