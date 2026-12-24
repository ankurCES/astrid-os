import QtQuick
import QtQuick3D

// One kind of thing in the world. `style` picks how it is painted, `clear` whether what is behind shines through.
Model {
    id: me
    property real style: 0
    property bool clear: false
    property bool timeless: false
    property real beat: 0   // seconds, for what moves by itself
    scale.y: deck.status.mode === "above" ? 6 : 1   // from high up, heights would not show
    castsShadows: false; receivesShadows: false
    materials: CustomMaterial {
        shadingMode: CustomMaterial.Unshaded
        cullMode: Material.NoCulling
        property real now: me.timeless ? 1e9 : deck.now
        property real pace: deck.pace
        property real range: deck.range
        property real style: me.style
        property real beat: me.beat
        property real mode: me.clear ? 1 : 0
        vertexShader: "stuff.vert"; fragmentShader: "stuff.frag"
        sourceBlend: me.clear ? CustomMaterial.One : CustomMaterial.NoBlend
        destinationBlend: me.clear ? CustomMaterial.OneMinusSrcAlpha : CustomMaterial.NoBlend
    }
}
