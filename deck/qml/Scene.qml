import QtQuick
import QtQuick3D
import QtQuick3D.Helpers

// The world in 3D, as the camera of app.py sees it.
View3D {
    id: view; objectName: "view"
    camera: eye
    environment: rich
    ExtendedSceneEnvironment { id: rich
        backgroundMode: SceneEnvironment.Color; clearColor: "black"; antialiasingMode: SceneEnvironment.MSAA; antialiasingQuality: SceneEnvironment.High; tonemapMode: SceneEnvironment.TonemapModeNone
        glowEnabled: true; glowStrength: 0.9; glowIntensity: 0.7; glowBloom: 0.0; glowHDRMinimumValue: 0.62; glowHDRScale: 1.6; glowQualityHigh: true; glowUseBicubicUpscale: true; glowBlendMode: ExtendedSceneEnvironment.GlowBlendMode.Additive
        glowLevel: ExtendedSceneEnvironment.GlowLevel.One | ExtendedSceneEnvironment.GlowLevel.Two | ExtendedSceneEnvironment.GlowLevel.Three | ExtendedSceneEnvironment.GlowLevel.Four
    }
    PerspectiveCamera { id: eye; clipNear: deck.status.mode === "above" ? 40 : 2; clipFar: 30000; fieldOfView: 54; position: deck.eye; eulerRotation: deck.turn }

    Layer { geometry: geo_streets; style: 0; timeless: true }
    Layer { geometry: geo_town; style: 6; visible: deck.status.on.town }
    Layer { geometry: geo_wifi; style: 1; visible: deck.status.on.wifi }
    Layer { geometry: geo_cell; style: 1; clear: true; visible: deck.status.on.cell }
    Layer { geometry: geo_sound; style: 2; clear: true; visible: deck.status.on.sound }
    Layer { geometry: geo_bars; style: 3; clear: true; visible: deck.status.on.sound }
    Layer { geometry: geo_track; style: 4; clear: true }
    Layer { geometry: geo_device; style: 3; clear: true; visible: deck.status.on.device }
    Layer { geometry: geo_moment; style: 3; clear: true; visible: deck.status.on.moment }
    Layer { geometry: geo_sky; position: Qt.vector3d(deck.here.x, deck.here.y - 3, deck.here.z); style: 5; clear: true; timeless: true; visible: deck.status.on.sky && deck.status.mode !== "above"; NumberAnimation on beat { from: 0; to: 1000; duration: 1000000; loops: Animation.Infinite } }

    // you: a ring, as on the phone
    Node {
        visible: !deck.empty; position: deck.here; eulerRotation.x: -90; readonly property real k: deck.status.mode === "above" ? 9 : 1; scale: Qt.vector3d(k, k, k)
        Rectangle { x: -11; y: -11; width: 22; height: 22; radius: 11; color: "transparent"; border.color: root.paper; border.width: 1.6; antialiasing: true }
        Rectangle { x: -3; y: -3; width: 6; height: 6; radius: 3; color: root.signal; antialiasing: true }
        Rectangle { id: pulse; x: -11; y: -11; width: 22; height: 22; radius: 11; color: "transparent"; border.color: root.signal; border.width: 0.8; antialiasing: true
            ParallelAnimation on opacity { loops: Animation.Infinite; NumberAnimation { target: pulse; property: "opacity"; from: 0.9; to: 0; duration: 2200 } NumberAnimation { target: pulse; property: "scale"; from: 1; to: 2.3; duration: 2200; easing.type: Easing.OutCubic } } }
    }

    Repeater3D { // photographs, standing at the kerb
        model: deck.pictures // a layer that is off is hidden, not emptied: Qt does not draw text or pictures in the world again once they were taken out
        Node {
            required property var modelData; visible: deck.status.on.photo && modelData.placed && deck.now >= modelData.t && deck.status.mode !== "above" && Math.hypot(modelData.x - deck.eye.x, modelData.z - deck.eye.z) > 45; position: Qt.vector3d(modelData.x, 21, modelData.z); eulerRotation.y: deck.turn.y; scale: Qt.vector3d(0.1, 0.1, 0.1)
            Item { readonly property real w: 210; readonly property real h: w * modelData.h / Math.max(modelData.w, 1); x: -w / 2; y: -h / 2; width: w; height: h
                Rectangle { anchors.fill: parent; anchors.margins: -7; color: "#0c0d10"; border.color: root.mist; border.width: 2; antialiasing: true }
                Image { anchors.fill: parent; source: deck.status.hidden ? "" : modelData.url; asynchronous: true; mipmap: true; sourceSize.width: 700; fillMode: Image.PreserveAspectCrop }
                Text { visible: !modelData.url || deck.status.hidden; anchors.centerIn: parent; text: deck.status.hidden ? "Photo" : "On the phone"; color: root.fog; font.family: root.face; font.pixelSize: 20 }
                Text { textFormat: Text.PlainText; anchors { top: parent.bottom; topMargin: 16; horizontalCenter: parent.horizontalCenter } width: 400; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; text: modelData.seen.replace(/ 0\.\d+/g, "").replace(/;/g, ", "); color: root.paper; font.family: root.face; font.pixelSize: 19 }
                Rectangle { anchors { top: parent.bottom; horizontalCenter: parent.horizontalCenter } width: 2; height: 210 - parent.h / 2; color: root.edge; z: -1 } }
        }
    }
    Repeater3D { // words that were in the air, floating over the place
        model: deck.clouds
        Node {
            id: cloud; required property var modelData; visible: deck.status.on.words && deck.now >= modelData.t && deck.status.mode !== "above"; position: Qt.vector3d(modelData.x, 58, modelData.z); eulerRotation.y: deck.turn.y; scale: Qt.vector3d(0.1, 0.1, 0.1)
            Repeater3D {
                model: cloud.modelData.words
                Node { required property var modelData; required property int index; position: Qt.vector3d(modelData.x * 10, modelData.y * 10, 0)
                    Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: modelData.text; color: root.themes[modelData.theme] || root.mist; opacity: Math.max(0.5, 1 - index * 0.02); font.family: root.face; font.weight: index < 4 ? Font.DemiBold : Font.Normal; font.pixelSize: modelData.size; renderType: Text.CurveRendering
                        Text { textFormat: Text.PlainText; anchors { top: parent.bottom; topMargin: -modelData.size * 0.12; horizontalCenter: parent.horizontalCenter } visible: text !== ""; text: modelData.also; color: root.fog; font.family: root.face; font.pixelSize: 24; renderType: Text.CurveRendering } } }
            }
            Node { y: cloud.modelData.low * 10 - 80; Text { textFormat: Text.PlainText; anchors.centerIn: parent; visible: cloud.modelData.place !== ""; text: cloud.modelData.place; color: root.paper; font.family: root.face; font.weight: Font.DemiBold; font.pixelSize: 50; renderType: Text.CurveRendering } }
        }
    }
}
