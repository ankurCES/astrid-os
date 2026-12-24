import QtQuick
import QtQuick3D

// Everything collected as one space of points; what the lens comes near grows until it says all it knows.
FocusScope {
    id: page; property bool byHand: false; property bool moved: false; property var open: explore.about(explore.pinned); readonly property var v: explore.view; readonly property real slack: explore.watching.on ? 16 * root.u : 5
    Component.onCompleted: explore.again()
    function go(i) { const w = explore.status.ways[i]; if (w) explore.arrange(w.key) }
    Connections { target: explore
        function onShowed() { page.open = explore.about(explore.pinned) }
        function onChanged() { for (let i = 0; i < chips.count; i++) chips.itemAt(i).j = -1; for (let i = 0; i < titles.count; i++) titles.itemAt(i).opacity = 0 }
        function onLaid(rows, names, lines) {
            for (const r of rows) { const c = chips.itemAt(r[0]); if (r[1] !== c.j) c.j = r[1]; c.x = r[2]; c.y = r[3]; c.s = r[4]; c.opacity = r[5]; c.west = r[6]; c.main = r[7] }
            const seen = {}; for (const n of names) { const t = titles.itemAt(n[0]); if (!t) continue; seen[n[0]] = 1; t.at = n[1]; t.y = n[2] - t.height / 2; t.size = Math.round(n[4]); t.opacity = n[3] } for (let i = 0; i < titles.count; i++) if (!seen[i]) titles.itemAt(i).opacity = 0
            for (let i = 0; i < links.count; i++) { const l = links.itemAt(i), p = lines[i]; l.visible = !!p; if (p) { l.x = p[0]; l.y = p[1]; l.width = Math.hypot(p[2] - p[0], p[3] - p[1]); l.rotation = Math.atan2(p[3] - p[1], p[2] - p[0]) * 180 / Math.PI } }
        } }
    FrameAnimation { running: true; onTriggered: explore.step(frameTime, area.mouseX, area.mouseY, area.containsMouse && (!page.byHand || explore.pointers.length > 0), page.width, page.height, root.u) }

    View3D { anchors.fill: parent; camera: flat; environment: SceneEnvironment { backgroundMode: SceneEnvironment.Color; clearColor: "black"; antialiasingMode: SceneEnvironment.NoAA; tonemapMode: SceneEnvironment.TonemapModeNone }
        OrthographicCamera { id: flat; z: 500; clipNear: 1; clipFar: 1000 }
        component Points: Model { id: me; property real style: 0; castsShadows: false; receivesShadows: false
            materials: CustomMaterial { shadingMode: CustomMaterial.Unshaded; cullMode: Material.NoCulling; vertexShader: "dots.vert"; fragmentShader: "dots.frag"; sourceBlend: CustomMaterial.One; destinationBlend: CustomMaterial.OneMinusSrcAlpha
                property real style: me.style; property real grain: explore.dot; property real there: explore.streets; property vector2d area: Qt.vector2d(page.width, page.height); property vector4d view: Qt.vector4d(page.v[0], page.v[1], page.v[2], page.v[3]); property vector4d lens: Qt.vector4d(page.v[4], page.v[5], page.v[6], page.v[7]); property vector3d ground: Qt.vector3d(explore.ground[0], explore.ground[1], explore.ground[2]) } }
        Points { geometry: geo_roads; style: 1; visible: explore.streets > 0.01; z: -1 }
        Points { geometry: geo_dots } }

    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; focus: true; property point from; cursorShape: explore.watching.on && root.projecting ? Qt.BlankCursor : Qt.ArrowCursor
        onPressed: m => { from = Qt.point(m.x, m.y); page.moved = false; page.forceActiveFocus() }
        onPositionChanged: m => { page.byHand = explore.pointers.length > 0; if (!pressed || !page.moved && Math.hypot(m.x - from.x, m.y - from.y) < page.slack) return; page.moved = true; explore.drag(m.x - from.x, m.y - from.y); from = Qt.point(m.x, m.y) }
        onReleased: m => { if (!page.moved) explore.tap(m.x, m.y) }
        onWheel: w => explore.pull((w.pixelDelta.y ? w.pixelDelta.y * 2 : w.angleDelta.y) / 420, w.x, w.y) }
    PinchHandler { target: null; onScaleChanged: d => explore.pull(Math.log(d) * 1.6, centroid.position.x, centroid.position.y) }

    Rectangle { x: page.v[4] - width / 2; y: page.v[5] - height / 2; width: page.v[6] * 2; height: width; radius: width / 2; color: "transparent"; border.color: root.edge; border.width: 1; antialiasing: true; opacity: Math.min(page.v[7], 1) * 0.8 // the lens
        Repeater { model: 4; Rectangle { required property int index; x: parent.width / 2 - width / 2 + (index % 2 ? 0 : (index - 1) * parent.width / 2); y: parent.height / 2 - height / 2 + (index % 2 ? (index - 2) * parent.height / 2 : 0); width: index % 2 ? 1.4 : 12 * root.u; height: index % 2 ? 12 * root.u : 1.4; color: root.mist } } }
    Repeater { id: links; model: 6; Rectangle { height: 1.2; color: root.signal; opacity: 0.55; transformOrigin: Item.Left; antialiasing: true; visible: false } }

    Repeater { id: titles; model: explore.titles
        Text { required property var modelData; property real at: 0; property int size: 14; x: at - width / 2; opacity: 0; visible: opacity > 0.01; textFormat: Text.StyledText; text: modelData.text.replace(/&/g, "&amp;").replace(/</g, "&lt;") + (modelData.big && modelData.n ? " <font color='#8e8e96'>" + modelData.n.toLocaleString(Qt.locale("en_US"), "f", 0) + "</font>" : ""); color: modelData.big ? root.paper : root.mist; font.family: root.face; font.pixelSize: size; style: Text.Outline; styleColor: "#d0000000"; Rectangle { visible: parent.modelData.shade; z: -1; anchors.fill: parent; anchors.margins: -5 * root.u; color: "#b8000000" } } }

    Repeater { id: chips; model: 44
        Item { id: chip; property int j: -1; property var it: ({}); property real s: 0; property bool west: false; property bool main: false; onJChanged: if (j >= 0) it = explore.about(j); visible: j >= 0 && j !== explore.pinned; opacity: 0; z: main ? 2 : 1
            readonly property real wide: Math.max(name.implicitWidth * name.scale, detail.visible ? detail.width : 0, more.visible ? more.width : 0) + 24 * root.u
            Rectangle { readonly property real off: (chip.main ? -1 : 8) * root.u; x: chip.west ? -width - off : off; y: -13 * root.u; width: chip.wide - (chip.main ? 0 : off); height: (more.visible ? 66 : detail.visible ? 46 : 26) * root.u; color: chip.main ? "#e6060709" : "#a8000000"; radius: chip.main ? 0 : 3; Corners { visible: chip.main && chip.s > 0.5; anchors.fill: parent; tint: chip.it.tint || root.mist; arm: 9 } }
            Rectangle { anchors.centerIn: parent; width: (5 + 5 * chip.s) * root.u; height: width; rotation: 45; color: chip.it.tint || "white"; antialiasing: true }
            Text { id: name; textFormat: Text.PlainText; x: chip.west ? -chip.wide + 8 * root.u : 14 * root.u; y: -height / 2; transformOrigin: Item.Left; scale: (12 + 5 * Math.min(chip.s, 1)) / 17; text: chip.it.name || ""; width: Math.min(implicitWidth, 330 * root.u); elide: Text.ElideRight; color: chip.main ? root.paper : root.mist; font.family: root.face; font.pixelSize: Math.round(17 * root.u); renderType: Text.CurveRendering }
            Label { id: detail; visible: chip.s > 0.56 && text !== ""; opacity: Math.min((chip.s - 0.56) * 6, 1); x: name.x; y: 11 * root.u; width: Math.min(implicitWidth, 300 * root.u); elide: Text.ElideRight; text: chip.it.detail || ""; color: root.mist }
            Label { id: more; visible: chip.main && chip.s > 0.75; opacity: Math.min((chip.s - 0.75) * 5, 1); x: name.x; y: (detail.visible ? 29 : 11) * root.u; width: Math.min(implicitWidth, 300 * root.u); elide: Text.ElideRight; text: [chip.it.when, chip.it.where].filter(Boolean).join(", ") } } }

    Item { visible: explore.pinned >= 0; x: explore.spot[0]; y: explore.spot[1]; width: 360 * root.u; height: facts.height; z: 3 // what was opened
        Rectangle { anchors.fill: parent; color: "#f0060709" } MouseArea { anchors.fill: parent }
        Facts { id: facts; width: parent.width; it: page.open } }
    Rectangle { x: chipGem.x - 7; y: chipGem.y - 7; width: 14; height: 14; rotation: 45; color: "transparent"; border.color: root.signal; border.width: 1.6; antialiasing: true; visible: explore.pinned >= 0 && links.count > 0 && !!links.itemAt(0) && links.itemAt(0).visible; QtObject { id: chipGem; readonly property var l: links.count ? links.itemAt(0) : null; readonly property real x: l ? l.x : 0; readonly property real y: l ? l.y : 0 } }

    Rectangle { width: parent.width; height: 120 * root.u; gradient: Gradient { GradientStop { position: 0; color: "#c0000000" } GradientStop { position: 1; color: "transparent" } } }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 130 * root.u; gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#d8000000" } } }
    Column { x: 30 * root.u; y: (root.projecting ? 30 : 34) * root.u; spacing: 5 * root.u
        Text { text: explore.ready ? explore.count.toLocaleString(Qt.locale("en_US"), "f", 0) + " things" : deck.empty && !deck.loading ? "Nothing collected yet" : "Reading everything in"; color: root.paper; font.family: root.face; font.pixelSize: Math.round(26 * root.u) }
        Label { visible: explore.ready; text: ({ kinds: "By kind, and names from A to Z around each ring", alike: "Names that read alike lie together", places: "Where they were, north up", time: "When they were found" })[explore.status.way]; color: root.mist } }

    Label { // how to use it, as long as nobody does
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: (root.touching ? 158 : 84) * root.u } visible: text !== ""; font.pixelSize: Math.round(15 * root.u); color: root.mist; style: Text.Outline; styleColor: "black"
        text: !explore.watching.on ? explore.watching.text || (band.status.on ? "" : band.status.text) : explore.watching.text === "Starting the camera" ? explore.watching.text : explore.watching.text !== "" ? "Raise a hand in front of the " + explore.watching.text + ". Point to look, pinch to open or hold, and spread two fingers of the other hand to come closer." : "" }

    Row { id: ways; anchors { left: root.touching ? undefined : parent.left; horizontalCenter: root.touching ? parent.horizontalCenter : undefined; leftMargin: 30 * root.u; bottom: parent.bottom; bottomMargin: (root.touching ? 88 : 20) * root.u } spacing: 8 * root.u; readonly property real k: root.touching ? 1.4 : 1
        Repeater { model: explore.status.ways; Hex { required property var modelData; k: ways.k; text: modelData.name; lit: explore.status.way === modelData.key; onPressed: explore.arrange(modelData.key) } }
        Hex { k: ways.k; visible: root.touching; text: "Show all"; onPressed: explore.home() } Hex { k: ways.k; visible: explore.watching.on; text: "Hands off"; onPressed: explore.hands(false) } }
    Row { visible: !root.touching; anchors { right: parent.right; rightMargin: 30 * root.u; bottom: parent.bottom; bottomMargin: 20 * root.u } spacing: 8 * root.u
        Hex { text: "Wander"; lit: explore.status.tour; onPressed: explore.flip("tour") } Hex { text: "Hide names"; lit: !explore.status.names; onPressed: explore.flip("names") } Hex { text: root.projecting ? "Leave full screen" : "Full screen"; onPressed: root.projecting = !root.projecting } Hex { text: "Use my hands"; onPressed: explore.hands(true) } Hex { visible: !band.status.on; text: "Use my band"; onPressed: band.use(true) } }
    Hex { visible: explore.watching.on && explore.watching.text !== "" && explore.watching.text !== "Starting the camera"; anchors { right: parent.right; rightMargin: 30 * root.u; top: parent.top; topMargin: 30 * root.u } text: "Other camera"; onPressed: explore.another() }

    Keys.onShortcutOverride: e => e.accepted = e.key === Qt.Key_Escape && (explore.pinned >= 0 || explore.zoom > 1.05)
    Keys.onPressed: e => { const k = e.key; if (k === Qt.Key_Escape) explore.home(); else if (k >= Qt.Key_1 && k <= Qt.Key_4 && !(e.modifiers & Qt.ControlModifier)) go(k - Qt.Key_1); else if (k === Qt.Key_F || k === Qt.Key_P) root.projecting = !root.projecting; else if (k === Qt.Key_H) explore.hands(!explore.watching.on); else if (k === Qt.Key_Space) explore.flip("tour"); else if (k === Qt.Key_N) explore.flip("names"); else if (k === Qt.Key_Plus || k === Qt.Key_Equal) explore.pull(0.5); else if (k === Qt.Key_Minus) explore.pull(-0.5); else return; e.accepted = true }
}
