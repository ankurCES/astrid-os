import QtQuick
import QtQuick.Dialogs
import QtQuick.Shapes
import QtQuick.Window
import QtQuick3D
import QtQuick3D.Helpers

Window {
    id: root
    width: startSize[0]; height: startSize[1]; minimumWidth: 960; minimumHeight: 600; visible: true; color: "black"; title: "Astrid Deck"; flags: testing ? Qt.Window | Qt.WindowDoesNotAcceptFocus | Qt.WindowStaysOnBottomHint : Qt.Window
    readonly property color paper: "#f2f2f3"; readonly property color mist: "#c4c4c8"; readonly property color fog: "#8e8e96"; readonly property color edge: "#4c4f59"; readonly property color glass: "#0c0d10"; readonly property color signal: "#d8b56a"
    readonly property string face: "Schibsted Grotesk"
    property bool projecting: false
    property string page: "world"
    readonly property bool casting: neb.status.state === "on"; property bool panel: false
    readonly property bool banded: band.status.on && !band.status.tv; readonly property bool touching: casting && neb.status.hands || explore.watching.on || banded; readonly property rect stagePlace: Qt.rect(stage.x, stage.y, stage.width, stage.height) // with hands on the wall, the controls are there too
    property real u: projecting ? Math.max(height / 720, 1.35) : casting ? Math.max(stage.height / 720, 1.2) : 1 // everything written is larger on a wall
    readonly property var themes: ({ food: "#ffb454", travel: "#82a9f2", shop: "#f48fcb", work: "#a9abff", school: "#79d5f3", home: "#f6e37e", play: "#62e08c", weather: "#bfedea", people: "#ff7db4", city: "#d5dce8" })
    property var plain: null

    // The projector: full screen on the second display if there is one, and back where it was afterwards.
    onProjectingChanged: {
        deck.project(projecting)
        // The window is moved, not given a new screen: that would make it anew, and the keyboard would stay with another app.
        if (projecting) { plain = [x, y, width, height]; const s = Qt.application.screens; const wall = s.length > 1 ? (s[0].name === root.screen.name ? s[1] : s[0]) : root.screen; root.x = wall.virtualX + 40; root.y = wall.virtualY + 40; Qt.callLater(() => { if (root.projecting) root.visibility = Window.FullScreen; root.awake() }) }
        else { root.visibility = Window.Windowed; if (plain) { root.x = plain[0]; root.y = plain[1]; root.width = plain[2]; root.height = plain[3] } awake() }
    }
    onPageChanged: { mind.wake(page); if (page === "world") world.forceActiveFocus() }
    function awake() { raise(); requestActivate(); page === "world" || !sheet.item ? world.forceActiveFocus() : sheet.item.forceActiveFocus() }
    function back() { if (panel) { panel = false; world.forceActiveFocus() } else if (page === "explore" && (explore.pinned >= 0 || explore.zoom > 1.05)) explore.home(); else if (page !== "world") page = "world"; else deck.choose(-1) } // one step back, without ever leaving the full screen
    property bool filled: false
    onVisibilityChanged: () => { if (root.visibility === Window.FullScreen) { filled = true; awake() } else if (filled && root.visibility === Window.Windowed) { filled = false; projecting = false } } // the system's own way out counts too
    onClosing: close => { if (projecting) { close.accepted = false; projecting = false } } // closing the wall is leaving it, not the app

    // Everything in here is what a projector on the network shows too; the controls below the stage stay on this screen.
    Item { id: stage; width: root.casting ? Math.min(root.width, (root.height - (root.touching ? 0 : 74)) * 16 / 9) : root.width; height: root.casting ? width * 9 / 16 : root.height; anchors.horizontalCenter: parent.horizontalCenter; clip: root.casting; Component.onCompleted: neb.show(stage)
    Rectangle { anchors.fill: parent; z: -3; color: "black" }
    Row { // for hands: large, and at the bottom, where someone standing at the wall can reach
        z: 6; visible: root.touching; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 * root.u } spacing: 10 * root.u
        Repeater { model: [["world", "World"], ["search", "Search"], ["patterns", "Patterns"], ["cameras", "Cameras"], ["explore", "Explore"]]; Hex { required property var modelData; k: 1.6; text: modelData[1]; lit: root.page === modelData[0]; onPressed: root.page = modelData[0] } }
        Item { visible: root.page !== "explore"; width: 14 * root.u; height: 1 }
        Hex { k: 1.6; visible: explore.watching.on && root.page !== "explore"; text: "Hands off"; onPressed: explore.hands(false) }
        Hex { k: 1.6; visible: root.page !== "explore"; opacity: root.page === "world" ? 1 : 0; enabled: opacity > 0; text: deck.status.playing ? "Pause" : "Play"; onPressed: deck.play() }
        Hex { k: 1.6; visible: root.page !== "explore"; opacity: root.page === "world" ? 1 : 0; enabled: opacity > 0; text: "Closer"; onPressed: deck.zoom(380) }
        Hex { k: 1.6; visible: root.page !== "explore"; opacity: root.page === "world" ? 1 : 0; enabled: opacity > 0; text: "Farther"; onPressed: deck.zoom(-380) }
        Hex { k: 1.6; visible: root.page !== "explore"; opacity: root.page === "world" ? 1 : 0; enabled: opacity > 0; text: deck.status.mode === "above" ? "Street" : "Above"; onPressed: deck.go(deck.status.mode === "above" ? "walk" : "above") }
    }
    Repeater { model: neb.pointers.length ? neb.pointers : band.pointers.length ? band.pointers : explore.pointers // a ring at each hand: gold when it holds something, filling up while a finger rests
        Item { required property var modelData; x: modelData.x * stage.width; y: modelData.y * stage.height; z: 20
            Rectangle { anchors.centerIn: parent; width: (parent.modelData.closed ? 26 : 40) * root.u; height: width; radius: width / 2; color: parent.modelData.closed ? "#60d8b56a" : "transparent"; border.color: parent.modelData.closed ? root.signal : root.paper; border.width: 2 * root.u; antialiasing: true; Behavior on width { NumberAnimation { duration: 90 } } }
            Rectangle { anchors.centerIn: parent; width: 40 * root.u * parent.modelData.held; height: width; radius: width / 2; color: "#90d8b56a"; antialiasing: true } } }
    Loader { z: 21; active: band.status.on; source: "Band.qml"; anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: (root.projecting || root.touching ? 24 : 72) * root.u } }
    Shape { id: bones; z: 19; anchors.fill: parent; visible: explore.skeleton.length > 0; preferredRendererType: Shape.CurveRenderer // the hands in front of the webcam, as lines only
        readonly property var fingers: [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [5, 9, 10, 11, 12], [9, 13, 14, 15, 16], [13, 17, 18, 19, 20], [0, 17]]
        ShapePath { strokeColor: "#70c4c4c8"; strokeWidth: 1.6 * root.u; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathMultiline { paths: { const out = []; for (const h of explore.skeleton) for (const f of bones.fingers) { const l = f.map(i => h[i]).filter(p => p.length).map(p => Qt.point(p[0] * stage.width, p[1] * stage.height)); if (l.length > 1) out.push(l) } return out } } }
        ShapePath { strokeColor: explore.caliper.length ? root.signal : "transparent"; strokeWidth: 1.6 * root.u; fillColor: "transparent"; startX: (explore.caliper[0] || 0) * stage.width; startY: (explore.caliper[1] || 0) * stage.height; PathLine { x: (explore.caliper[2] || 0) * stage.width; y: (explore.caliper[3] || 0) * stage.height } } }
    View3D {
        id: view; objectName: "view"
        anchors.fill: parent; camera: eye; z: -2; visible: root.page === "world"; onWidthChanged: deck.sized(width, height); onHeightChanged: deck.sized(width, height)
        environment: ExtendedSceneEnvironment {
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
    FrameAnimation { running: root.page === "world"; onTriggered: deck.tick(frameTime) }

    // names in the world, on lines of 45 degrees
    Repeater {
        id: tags; model: deck.status.mode === "above" ? [] : deck.labels
        Item {
            required property var modelData; readonly property vector3d p: { deck.eye; return view.mapFrom3DScene(Qt.vector3d(modelData.x, modelData.y, modelData.z)) }
            readonly property bool far: modelData.kind === "sky"; x: p.x; y: p.y; visible: p.z > 0 && p.x > 24 && p.x < stage.width - 60 && p.y > 40 && p.y < stage.height - 150 * root.u && !(p.x > stage.width - 300 * root.u && p.y < 420 * root.u) && !(p.x < 420 * root.u && p.y < 230 * root.u)
            Shape { visible: !far; preferredRendererType: Shape.CurveRenderer; ShapePath { strokeColor: modelData.tint; strokeWidth: 1; fillColor: "transparent"; startX: 0; startY: -2; PathLine { x: 12 * root.u; y: -2 - 12 * root.u } PathLine { x: 20 * root.u; y: -2 - 12 * root.u } } }
            Text { textFormat: Text.PlainText; x: far ? -width / 2 : 25 * root.u; y: far ? (modelData.y > 20 ? 22 + 6 * root.u : -8) : -21 * root.u; text: modelData.text; color: far ? root.fog : modelData.kind === "wifi" ? root.mist : modelData.tint; font.family: root.face; font.pixelSize: (far ? 11 : 13) * root.u; style: Text.Outline; styleColor: "#c0000000" }
        }
    }
    Item { // what was clicked, inside four corners
        visible: deck.chosen.i !== undefined; readonly property vector3d p: { deck.eye; return deck.chosen.i === undefined ? Qt.vector3d(0, 0, 0) : view.mapFrom3DScene(Qt.vector3d(deck.chosen.x, deck.chosen.y, deck.chosen.z)) }
        x: Math.min(Math.max(p.x, 20), stage.width - 340); y: Math.min(Math.max(p.y, 90), stage.height - 220); opacity: p.z > 0 ? 1 : 0
        Corners { x: -22; y: -22; width: 44; height: 44; tint: deck.chosen.tint || "white"; arm: 9 }
        Rectangle { x: 34; y: -20; width: Math.max(words.implicitWidth + 32, 200); height: words.implicitHeight + 24; color: "#e60c0d10"; Corners { anchors.fill: parent; tint: root.edge; arm: 8 }
            Column { id: words; x: 16; y: 12; spacing: 3
                Label { text: deck.chosen.name || ""; color: root.paper; font.pixelSize: 17; font.weight: Font.DemiBold } Label { text: deck.chosen.detail || ""; visible: text !== ""; color: root.mist; width: Math.min(implicitWidth, 300); wrapMode: Text.Wrap } Label { text: "First heard " + (deck.chosen.when || ""); color: root.fog } } }
    }

    MouseArea { // the world itself
        id: world; anchors.fill: parent; z: -1; hoverEnabled: root.projecting; cursorShape: root.projecting && !leave.wanted ? Qt.BlankCursor : Qt.ArrowCursor; property point from; property bool moved: false; focus: true
        onPressed: m => { from = Qt.point(m.x, m.y); moved = false; forceActiveFocus() }
        onPositionChanged: m => { if (root.projecting) { leave.wanted = true; rest.restart() } if (!pressed) return; if (!moved && Math.hypot(m.x - from.x, m.y - from.y) < 5) return; moved = true; deck.drag(m.x - from.x, m.y - from.y); from = Qt.point(m.x, m.y) }
        onReleased: m => { if (!moved && !root.projecting) deck.pick(view.mapTo3DScene(Qt.vector3d(m.x, m.y, 0)), view.mapTo3DScene(Qt.vector3d(m.x, m.y, 100))) }
        onDoubleClicked: if (deck.chosen.i !== undefined) deck.visit(deck.chosen.i)
        onWheel: w => deck.zoom(w.pixelDelta.y ? w.pixelDelta.y * 2 : w.angleDelta.y)
        Keys.onPressed: e => key(e, true)
        Keys.onReleased: e => key(e, false)
        function key(e, down) {
            const move = { [Qt.Key_W]: "w", [Qt.Key_A]: "a", [Qt.Key_S]: "s", [Qt.Key_D]: "d", [Qt.Key_Q]: "q", [Qt.Key_E]: "e", [Qt.Key_Shift]: "shift" }[e.key]
            if (move && !(e.modifiers & Qt.ControlModifier)) { if (down && move !== "shift" && deck.status.mode !== "fly" && !root.projecting) deck.go("fly"); deck.hold(move, down); e.accepted = true; return }
            if (!down) return
            if (e.key === Qt.Key_Space) deck.play(); else if (e.key === Qt.Key_P) root.projecting = !root.projecting; else if (e.key === Qt.Key_Escape) { if (root.projecting) root.projecting = false; else deck.choose(-1) }
            else if (e.key === Qt.Key_N) deck.toggle("hidden"); else if (e.key === Qt.Key_1) deck.go("walk"); else if (e.key === Qt.Key_2) deck.go("fly"); else if (e.key === Qt.Key_3) deck.go("above"); else if (e.key === Qt.Key_T) deck.toggle("all")
            else if (e.key === Qt.Key_Plus || e.key === Qt.Key_Equal) deck.fast(1.5); else if (e.key === Qt.Key_Minus) deck.fast(1 / 1.5); else if (e.key === Qt.Key_Right) deck.seek(deck.at + 0.01); else if (e.key === Qt.Key_Left) deck.seek(deck.at - 0.01); else if (e.key === Qt.Key_Slash) root.page = "search"; else return
            e.accepted = true
        }
    }

    // shade behind the writing
    Rectangle { width: parent.width; height: 210 * root.u; z: -0.5; gradient: Gradient { GradientStop { position: 0; color: "#c8000000" } GradientStop { position: 1; color: "transparent" } } }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 210 * root.u; z: -0.5; gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#e6000000" } } }

    Row { // where and when
        x: 30 * root.u; y: (root.projecting ? 30 : 38) * root.u; spacing: 20 * root.u; visible: !deck.empty
        Column {
            Row { spacing: 8 * root.u; Text { id: clock; text: deck.hud.clock || ""; color: root.paper; font.family: root.face; font.pixelSize: 58 * root.u; font.letterSpacing: -1.5 } Text { anchors.baseline: clock.baseline; text: deck.hud.half || ""; color: root.fog; font.family: root.face; font.pixelSize: 17 * root.u } }
            Label { text: deck.hud.date || ""; font.pixelSize: 15 * root.u; color: root.mist }
            Label { text: deck.hud.street || ""; font.pixelSize: 21 * root.u; color: root.paper; topPadding: 6 * root.u; font.weight: Font.Medium }
        }
        Column { visible: (deck.hud.db || 0) > 0 && deck.status.on.sound; topPadding: 12 * root.u; leftPadding: 14 * root.u
            Row { spacing: 6 * root.u; Text { id: big; text: deck.hud.db || ""; color: deck.hud.tint || root.mist; font.family: root.face; font.pixelSize: 40 * root.u } Label { anchors.baseline: big.baseline; text: "dB" } }
            Label { text: (deck.hud.sound || "") + (deck.hud.peak ? ", peak " + deck.hud.peak : ""); color: root.mist } }
    }

    Rectangle { anchors.right: parent.right; width: 330 * root.u; height: 420 * root.u; z: -0.5; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "transparent" } GradientStop { position: 0.5; color: "#a0000000" } } }
    Rectangle { width: 460 * root.u; height: 260 * root.u; z: -0.5; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#c0000000" } GradientStop { position: 1; color: "transparent" } } }
    Column { // the layers, and how much of each has been found so far
        id: legend; anchors { right: parent.right; rightMargin: 30 * root.u; top: parent.top; topMargin: 44 * root.u } width: 226 * root.u; spacing: 1; visible: !deck.empty
        Repeater {
            model: deck.layers
            Item {
                id: row; required property var modelData; readonly property bool on: deck.status.on[modelData.key]; readonly property int have: deck.hud.counts ? (modelData.key === "sky" ? (deck.hud.sky ? deck.hud.sky[0] + deck.hud.sky[1] : 0) : deck.hud.counts[modelData.key] || 0) : 0; readonly property int most: deck.hud.totals ? deck.hud.totals[modelData.key] || 0 : 0
                visible: most > 0 || modelData.key === "sky" || modelData.key === "town"; width: parent.width; height: 25 * root.u; opacity: on ? 1 : 0.4; activeFocusOnTab: !root.projecting; Accessible.role: Accessible.CheckBox; Accessible.name: modelData.name; Accessible.checked: on; Keys.onReturnPressed: deck.toggle(modelData.key)
                Rectangle { anchors { left: parent.left; verticalCenter: parent.verticalCenter } width: 7 * root.u; height: width; rotation: 45; color: row.on ? row.modelData.tint : "transparent"; border.color: row.modelData.tint; antialiasing: true }
                Label { x: 20 * root.u; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.name; color: ma.containsMouse || row.activeFocus ? root.paper : root.mist } Label { anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: row.modelData.key === "town" && !row.most ? (row.on ? "Fetching" : "Get") : row.have.toLocaleString(Qt.locale("en_US"), "f", 0); color: root.paper }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#1a1b20"; Rectangle { height: 1; width: parent.width * (row.most ? row.have / row.most : 0); color: row.modelData.tint; opacity: 0.7 } }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: !root.projecting; enabled: !root.projecting; cursorShape: Qt.PointingHandCursor; onClicked: deck.toggle(row.modelData.key) }
            }
        }
        Text { visible: deck.status.on.town && (deck.hud.totals ? deck.hud.totals.town : 0) > 0; width: parent.width; topPadding: 10 * root.u; wrapMode: Text.Wrap; text: deck.credit; color: root.fog; font.family: root.face; font.pixelSize: Math.round(10 * root.u) }
        Repeater { // two of them in more detail: how safe the networks around are, and which satellites help
            model: [{ of: deck.hud.around || 0, text: (deck.hud.around || 0) + " networks within 90 m", mix: deck.hud.mix || [], on: deck.status.on.wifi && (deck.hud.around || 0) > 0 }, { of: deck.hud.use || 0, text: (deck.hud.use || 0) + " of " + (deck.hud.sky || [0])[0] + " satellites strong enough", mix: deck.hud.systems || [], on: deck.status.on.sky && (deck.hud.sky || [0])[0] > 0 }]
            Column { id: more; required property var modelData; width: legend.width; topPadding: 18 * root.u; spacing: 7 * root.u; visible: modelData.on
                Label { text: more.modelData.text; color: root.mist }
                Row { width: parent.width; spacing: 2; visible: more.modelData.of > 0; Repeater { model: more.modelData.mix; Rectangle { required property var modelData; height: 5 * root.u; width: Math.max(3, (legend.width - 8) * modelData.n / Math.max(more.modelData.of, 1)); color: modelData.tint } } }
                Flow { width: parent.width; spacing: 10 * root.u; visible: more.modelData.of > 0; Repeater { model: more.modelData.mix; Row { required property var modelData; spacing: 5 * root.u; Rectangle { width: 5 * root.u; height: width; rotation: 45; anchors.verticalCenter: parent.verticalCenter; color: modelData.tint } Label { text: modelData.name + " " + modelData.n; font.pixelSize: 11.5 * root.u } } } } }
        }
    }

    Item { // the whole trip as sound and new signals; drag it
        id: time; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 30 * root.u; rightMargin: 30 * root.u; bottomMargin: (root.touching ? 88 : root.projecting || root.casting ? 22 : 66) * root.u } height: 62 * root.u; visible: !deck.empty
        Canvas { id: chart; anchors.fill: parent; property var line: deck.line; onLineChanged: requestPaint(); onWidthChanged: requestPaint()
            onPaint: { const g = getContext("2d"); g.reset(); if (!line.db) return; const n = line.db.length, w = width / n, m = height * 0.6; for (let i = 0; i < n; i++) { if (line.db[i] > 0) { const h = 2 + line.db[i] * (m - 4); g.fillStyle = line.tint[i]; g.fillRect(i * w, m - h, Math.max(w - 1, 1), h) } if (line.new[i] > 0) { g.fillStyle = "#82a9f2"; g.globalAlpha = 0.75; g.fillRect(i * w, m + 3, Math.max(w - 1, 1), 1 + line.new[i] * height * 0.14); g.globalAlpha = 1 } } } }
        Rectangle { anchors { right: parent.right } width: parent.width * (1 - deck.at); height: parent.height * 0.8; color: "#a0000000"; visible: !deck.status.all }
        Repeater { model: deck.line.ticks || []; Label { required property var modelData; x: modelData.f * time.width; y: time.height * 0.8; text: modelData.text; font.pixelSize: 11 * root.u } }
        Rectangle { x: deck.at * parent.width - 0.5; y: -6; width: 1.4; height: parent.height * 0.8 + 8; color: root.paper; Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: -5; width: 8; height: 8; rotation: 45; color: root.signal; antialiasing: true } }
        MouseArea { anchors.fill: parent; anchors.topMargin: -10; enabled: !root.projecting; cursorShape: Qt.PointingHandCursor; onPressed: m => deck.seek(m.x / width); onPositionChanged: m => deck.seek(m.x / width) }
    }

    Column { visible: deck.empty; anchors.centerIn: parent; spacing: 14; Image { anchors.horizontalCenter: parent.horizontalCenter; source: "mark.svg"; sourceSize.width: 150 } Text { anchors.horizontalCenter: parent.horizontalCenter; text: deck.loading ? "Reading the map" : "Nothing to show yet"; color: root.paper; font.family: root.face; font.pixelSize: 24 } Label { anchors.horizontalCenter: parent.horizontalCenter; text: deck.loading ? "This takes a few seconds." : "Plug in the phone. Its drives, sound map and memory appear here by themselves. Or drop a WiGLE file here."; font.pixelSize: 15 } Label { anchors.horizontalCenter: parent.horizontalCenter; text: deck.status.text; color: root.mist } }

    // the other screens lie over the world, which rests meanwhile
    Rectangle { anchors.fill: parent; z: 5; color: "black"; visible: root.page !== "world"; MouseArea { anchors.fill: parent; onClicked: forceActiveFocus() }
        Loader { id: sheet; readonly property real k: root.page === "explore" ? 0 : root.u; anchors { fill: parent; topMargin: (root.projecting ? 40 : 84) * k; leftMargin: 30 * k; rightMargin: 30 * k; bottomMargin: (root.touching ? 92 : 24) * k } source: root.page === "world" ? "" : root.page[0].toUpperCase() + root.page.slice(1) + ".qml"; focus: true; onLoaded: item.forceActiveFocus() }
    }
    }

    Hex { // on the wall there are no buttons, except this one while the mouse moves
        id: leave; property bool wanted: false; visible: root.projecting && wanted; anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 26 * root.u } text: "Leave projector mode"; onPressed: root.projecting = false
        Timer { id: rest; interval: 3000; onTriggered: leave.wanted = false }
    }
    Column { // devices on USB besides the phone, and what they hear
        z: 6; visible: !root.projecting && !root.touching && root.page === "world"; anchors { right: parent.right; rightMargin: 30; bottom: parent.bottom; bottomMargin: 136 } spacing: 6
        Repeater { model: deck.gear; Row { required property var modelData; anchors.right: parent.right; spacing: 9
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 6; height: 6; radius: 3; color: modelData.alert ? "#f0686c" : "#62e08c"; SequentialAnimation on opacity { running: modelData.busy; loops: Animation.Infinite; alwaysRunToEnd: true; NumberAnimation { to: 0.2; duration: 400 } NumberAnimation { to: 1; duration: 400 } } }
            Label { text: modelData.name; color: root.paper } Label { text: modelData.text; color: modelData.alert ? "#f0686c" : root.fog } Label { visible: modelData.battery >= 0; text: modelData.battery + "%"; color: root.mist } } }
    }
    Item { // what you can do
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 20; leftMargin: 30; rightMargin: 30 } height: 34; visible: !root.projecting && !root.touching && root.page === "world"
        Row { id: moves; spacing: 8
            Hex { text: deck.status.playing ? "Pause" : "Play"; width: 84; lit: deck.status.playing; onPressed: deck.play() } Item { width: 6; height: 1 }
            Repeater { model: [["walk", "Walk"], ["fly", "Fly"], ["above", "Above"]]; Hex { required property var modelData; text: modelData[1]; lit: deck.status.mode === modelData[0]; onPressed: deck.go(modelData[0]) } } Item { width: 6; height: 1 }
            Hex { text: "Slower"; onPressed: deck.fast(1 / 1.5) } Label { anchors.verticalCenter: parent.verticalCenter; text: deck.status.speed.toFixed(1) + "x"; width: 32; horizontalAlignment: Text.AlignHCenter; color: root.mist } Hex { text: "Faster"; onPressed: deck.fast(1.5) } }
        Row { id: views; anchors.right: parent.right; spacing: 8
            Label { width: Math.min(implicitWidth, Math.max(moves.parent.width - moves.width - views.spacing - 50 - views.children.reduce((w, c) => w + (c === this ? 0 : c.width + 8), 0), 0)); visible: width > 60; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; rightPadding: 10; text: deck.status.text; Rectangle { x: -14; anchors.verticalCenter: parent.verticalCenter; width: 6; height: 6; radius: 3; color: deck.status.way === "usb" ? "#62e08c" : deck.status.way === "git" ? "#82a9f2" : deck.status.way === "file" ? root.signal : root.edge } MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: deck.sync() } }
            Hex { text: deck.status.survey ? "Close survey" : "Open survey"; onPressed: deck.status.survey ? deck.shut() : picker.open() } Hex { text: "Everything"; lit: deck.status.all; onPressed: deck.toggle("all") } Hex { text: "Hide names"; lit: deck.status.hidden; onPressed: deck.toggle("hidden") } }
    }

    Row { z: 6; visible: !root.projecting && !root.touching; anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 26 } spacing: 8
        Repeater { model: [["world", "World"], ["search", "Search"], ["patterns", "Patterns"], ["cameras", "Cameras"], ["explore", "Explore"]]; Hex { required property var modelData; text: modelData[1]; lit: root.page === modelData[0]; onPressed: root.page = modelData[0] } } Hex { text: "Projector"; lit: root.panel || root.casting; onPressed: root.panel = !root.panel } }
    Loader { z: 7; active: root.panel; source: "Nebula.qml"; anchors { top: parent.top; right: parent.right; bottom: parent.bottom } width: 400 }
    Repeater { model: ["world", "search", "patterns", "cameras", "explore"]; Item { required property string modelData; required property int index; Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: root.page = modelData } } }
    FileDialog { id: picker; title: "Open a WiGLE survey"; fileMode: FileDialog.OpenFiles; nameFilters: ["WiGLE files (*.csv *.gz)"]; onAccepted: { root.page = "world"; deck.open(selectedFiles) } }
    Shortcut { sequences: [StandardKey.Open]; enabled: !root.projecting; onActivated: picker.open() }
    DropArea { z: 30; anchors.fill: parent; enabled: !root.projecting; keys: ["text/uri-list"]; onDropped: d => { root.page = "world"; deck.open(d.urls) } Rectangle { anchors { fill: parent; margins: 10 } visible: parent.containsDrag; color: "#80000000"; border.color: root.signal; Label { anchors.centerIn: parent; text: "Drop to open the survey"; color: root.paper; font.pixelSize: 21 } } }
    Shortcut { sequence: "Escape"; enabled: root.page !== "world" || root.panel; onActivated: if (root.panel) { root.panel = false; world.forceActiveFocus() } else root.projecting ? root.projecting = false : root.page = "world" }
}
