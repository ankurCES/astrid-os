import QtQuick

// What stands out in everything collected, and a map where alike things lie together.
FocusScope {
    id: page; readonly property var m: mind.map
    Text { visible: !mind.found.length; anchors.centerIn: parent; text: mind.working ? "Looking for patterns" : "Not enough collected yet to find patterns"; color: root.mist; font.family: root.face; font.pixelSize: 22 * root.u }

    Item { // the map of likenesses: drag to move, wheel to come closer
        id: sky; visible: (page.m.x || []).length > 0; width: parent.width * 0.55; height: parent.height; clip: true
        property real k: 1; property real ox: 0; property real oy: 0; readonly property real side: Math.min(width, height) - 60 * root.u; property int near: -1
        function px(x) { return width / 2 + (x - 0.5) * side * k * width / height * 0.94 + ox } function py(y) { return height / 2 + (y - 0.5) * side * k + oy }
        onKChanged: dots.requestPaint(); onOxChanged: dots.requestPaint(); onOyChanged: dots.requestPaint()
        Canvas { id: dots; anchors.fill: parent; property var data_: page.m; onData_Changed: requestPaint(); onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
            onPaint: { const g = getContext("2d"); g.reset(); const m = page.m; if (!m.x) return; const s = Math.min(2.6 * root.u * Math.sqrt(sky.k), 9); for (let i = 0; i < m.x.length; i++) { const x = sky.px(m.x[i]), y = sky.py(m.y[i]); if (x < 0 || y < 0 || x > width || y > height) continue; g.fillStyle = m.tint[i]; g.globalAlpha = 0.85; g.fillRect(x - s / 2, y - s / 2, s, s) } } }
        Repeater { model: page.m.groups || []; Text { required property var modelData; textFormat: Text.PlainText; x: sky.px(modelData.x) - width / 2; y: sky.py(modelData.y) - height / 2; text: modelData.name; color: root.paper; font.family: root.face; font.pixelSize: Math.min(12 + Math.sqrt(modelData.n), 24) * root.u; style: Text.Outline; styleColor: "#e0000000" } }
        MouseArea { id: hand; anchors.fill: parent; hoverEnabled: true; property point from; property bool moved: false; cursorShape: sky.near >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
            onPressed: e => { from = Qt.point(e.x, e.y); moved = false } onWheel: e => { const f = Math.exp(e.angleDelta.y / 600), n = Math.min(Math.max(sky.k * f, 1), 30), q = n / sky.k; sky.ox = (e.x - width / 2) * (1 - q) + sky.ox * q; sky.oy = (e.y - height / 2) * (1 - q) + sky.oy * q; sky.k = n }
            onPositionChanged: e => { if (pressed) { if (!moved && Math.hypot(e.x - from.x, e.y - from.y) < 4) return; moved = true; sky.ox += e.x - from.x; sky.oy += e.y - from.y; from = Qt.point(e.x, e.y); return } let b = 100, w = -1; for (let i = 0; i < page.m.x.length; i++) { const x = sky.px(page.m.x[i]) - e.x, y = sky.py(page.m.y[i]) - e.y, d = x * x + y * y; if (d < b) { b = d; w = i } } sky.near = w }
            onReleased: if (!moved && sky.near >= 0) mind.pick(page.m.j[sky.near]) }
        Corners { visible: sky.near >= 0; x: sky.near >= 0 ? sky.px(page.m.x[sky.near]) - 9 : 0; y: sky.near >= 0 ? sky.py(page.m.y[sky.near]) - 9 : 0; width: 18; height: 18; arm: 5; tint: root.paper }
        Corners { anchors.fill: parent }
        Facts { width: Math.min(360 * root.u, parent.width - 40); x: 18 * root.u; anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * root.u; visible: it.name !== undefined && page.picked; Rectangle { anchors.fill: parent; z: -1; color: "#f0050607" } }
    }
    property bool picked: false
    Connections { target: mind; function onPicked() { page.picked = true } }

    ListView { // what was found, in sentences
        id: list; visible: mind.found.length > 0; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; left: sky.visible ? sky.right : parent.left; leftMargin: sky.visible ? 34 * root.u : 0 } clip: true; spacing: 30 * root.u; model: mind.found; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 4000
        delegate: Column { id: item; required property var modelData; width: list.width; spacing: 5 * root.u
            Text { width: parent.width; textFormat: Text.PlainText; text: item.modelData.title; color: root.paper; font.family: root.face; font.pixelSize: 21 * root.u; wrapMode: Text.Wrap }
            Label { width: parent.width; text: item.modelData.text; font.pixelSize: 14 * root.u; wrapMode: Text.Wrap; bottomPadding: 6 * root.u; lineHeight: 1.2 }
            Repeater { model: item.modelData.rows; Item { required property var modelData; width: item.width; height: 40 * root.u; Rectangle { anchors.fill: parent; color: over.containsMouse && modelData.j >= 0 ? "#16181d" : "transparent" } Rectangle { x: 4 * root.u; y: 11 * root.u; width: 6 * root.u; height: width; rotation: 45; color: modelData.tint; antialiasing: true }
                Label { x: 22 * root.u; y: 4 * root.u; width: parent.width - 30 * root.u; text: modelData.name; color: root.mist; font.pixelSize: 14 * root.u; elide: Text.ElideRight } Label { x: 22 * root.u; y: 21 * root.u; width: parent.width - 30 * root.u; text: modelData.detail; font.pixelSize: 12.5 * root.u; elide: Text.ElideRight }
                MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: modelData.j >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: mind.pick(modelData.j) } } } } }
}
