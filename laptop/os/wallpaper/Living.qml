import QtQuick
import QtQuick.Window

// It needs nothing from outside this folder: the desktop (wallpaper.qml), the lock and the sign-in (../door/Door.qml) show it.
// A thing made of letters, behind everything: a cherry tree that sways, an instrument that plays. Its points come from wallpaper/forms.py as one picture of numbers. Three small steps on the graphics chip: the points, which letter stands where, and the letters
Item {
    id: l
    property var thing: null; readonly property int count: thing?.count ?? 0        // what `wallpaper draw` says about one
    property real t: 0; readonly property real turn: thing?.front === null || thing?.front === undefined ? t * .03 : thing.front + .38 * Math.sin(t * .07); property real there: 1; property real much: .5; property bool day: false
    property size cell: Qt.size(6, 12); readonly property int cols: Math.ceil(width / cell.width); readonly property int rows: Math.ceil(height / cell.height)
    readonly property alias ready: pic.ready
    Image { id: pic; readonly property bool ready: status === Image.Ready; source: l.thing ? "file://" + l.thing.png : ""; visible: false; smooth: false; cache: false }
    Item {
        id: dots
        width: l.cols * 2; height: l.rows * 4
        Repeater {
            model: pic.ready ? Math.ceil(l.count / 10900) : 0       // a mesh has 65,536 corners at most, and a point takes six
            ShaderEffect {
                required property int index
                anchors.fill: parent; blending: false; mesh: GridMesh { resolution: Qt.size(count * 3 - 1, 1) }
                property var data: pic; property real from: index * 10900; property real count: Math.min(10900, l.count - from); property real t: l.t; property real turn: l.turn; property real lean: .07; property real there: l.there; property real loose: l.thing?.loose ?? 0; property real sway: l.thing?.sway ?? 0
                property real light: l.day ? 1 : 0; property real big: 1.1; property real tall: dots.height * .70; property point mid: Qt.point(dots.width / 2, dots.height * .51)
                function put(i, k) { const v = l.thing?.moves[i]?.[k] ?? [0, 0, 0, 0]; return Qt.vector4d(v[0], v[1], v[2], v[3]) }
                property vector4d at1: put(0, 0); property vector4d by1: put(0, 1); property vector4d at2: put(1, 0); property vector4d by2: put(1, 1); property vector4d at3: put(2, 0); property vector4d by3: put(2, 1); property vector4d at4: put(3, 0); property vector4d by4: put(3, 1)
                vertexShader: "shaders/living.vert.qsb"; fragmentShader: "shaders/living.frag.qsb"; onLogChanged: if (log) console.warn(log)
            }
        }
    }
    component Kept: ShaderEffectSource { visible: false; smooth: false; hideSource: true }        // what has "visible: false" itself is painted once and never again
    Kept { id: keptDots; sourceItem: dots; textureSize: Qt.size(l.cols * 2, l.rows * 4) }
    // All 95 letters in one picture. Made smaller by itself it says how much ink each has in which corner
    Item { id: abc; width: 512; height: 384; visible: false; Repeater { model: 95; Text { required property int index; x: index % 16 * 32; y: Math.floor(index / 16) * 64 + 49 - baselineOffset; width: 32; horizontalAlignment: Text.AlignHCenter; text: String.fromCharCode(32 + index); textFormat: Text.PlainText; color: "#ffffff"; font { family: "JetBrains Mono"; pixelSize: 52; weight: 700 } } } }
    Kept { id: keptLetters; sourceItem: abc; textureSize: Qt.size(512, 384); mipmap: true; smooth: true }
    ShaderEffect { id: chosen; width: l.cols; height: l.rows; blending: false; property var points: keptDots; property var letters: keptLetters; property size cells: Qt.size(l.cols, l.rows); property real light: l.day ? 1 : 0; fragmentShader: "shaders/cell.frag.qsb"; onLogChanged: if (log) console.warn(log) }
    Kept { id: keptCells; sourceItem: chosen; textureSize: Qt.size(l.cols, l.rows) }
    ShaderEffect { width: l.cols * l.cell.width; height: l.rows * l.cell.height; property var made: keptCells; property var letters: keptLetters; property size cells: Qt.size(l.cols, l.rows); property size size: Qt.size(width * Screen.devicePixelRatio, height); property real light: l.day ? 1 : 0; property real much: l.much; fragmentShader: "shaders/letter.frag.qsb"; onLogChanged: if (log) console.warn(log) }
}
