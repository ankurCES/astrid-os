import QtQuick
import QtQuick3D

// The points of the Explore screen, moved by the graphics chip.
View3D { camera: flat; environment: SceneEnvironment { backgroundMode: SceneEnvironment.Color; clearColor: "black"; antialiasingMode: SceneEnvironment.NoAA; tonemapMode: SceneEnvironment.TonemapModeNone }
    OrthographicCamera { id: flat; z: 500; clipNear: 1; clipFar: 1000 }
    component Points: Model { id: me; property real style: 0; castsShadows: false; receivesShadows: false
        materials: CustomMaterial { shadingMode: CustomMaterial.Unshaded; cullMode: Material.NoCulling; vertexShader: "dots.vert"; fragmentShader: "dots.frag"; sourceBlend: CustomMaterial.One; destinationBlend: CustomMaterial.OneMinusSrcAlpha
            property real style: me.style; property real grain: explore.dot; property real there: explore.streets; property vector2d area: Qt.vector2d(page.width, page.height); property vector4d view: Qt.vector4d(page.v[0], page.v[1], page.v[2], page.v[3]); property vector4d lens: Qt.vector4d(page.v[4], page.v[5], page.v[6], page.v[7]); property vector3d ground: Qt.vector3d(explore.ground[0], explore.ground[1], explore.ground[2]) } }
    Points { geometry: geo_roads; style: 1; visible: explore.streets > 0.01; z: -1 }
    Points { geometry: geo_dots } }
