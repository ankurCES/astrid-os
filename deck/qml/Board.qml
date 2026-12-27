import QtQuick

// One page of the uConsole: rows to walk through with the arrow keys. What they say and do is in station.py.
Item {
    id: page; readonly property bool starry: station.sky.length > 0 || station.kind === "sky"; readonly property bool coded: station.qr.length > 0
    Text { id: title; x: 28; y: 18; width: parent.width - 56 - note.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: station.title; color: root.paper; font { family: root.face; pixelSize: 31; weight: Font.Medium } }
    Said { id: note; anchors { right: parent.right; rightMargin: 28; baseline: title.baseline } text: station.note; font.pixelSize: 19 }
    ListView {
        id: list; x: 14; y: 70; width: parent.width - 28 - (page.starry || page.coded ? 372 : 0); height: parent.height - y - 8; clip: true; model: station.list; highlightMoveDuration: 0; reuseItems: true; property int at: station.mark; onAtChanged: show(); onCountChanged: Qt.callLater(show); function show() { if (at >= 0) positionViewAtIndex(at, ListView.Contain); if (at === 1 || at === 0) positionViewAtBeginning() }
        delegate: Item {
            id: line; required property var row; required property int index; readonly property bool lit: station.mark === index && station.inside; readonly property bool plain: row.kind === "head" || row.kind === "text"; width: ListView.view.width; height: row.kind === "head" ? 46 : row.kind === "text" ? words.implicitHeight + 24 : row.kind === "para" ? para.implicitHeight + 26 : row.kind === "code" ? 108 : row.sub || row.kind === "meter" ? 72 : 58
            Rectangle { anchors { fill: parent; topMargin: 1; bottomMargin: 1 } visible: line.lit; color: "#1b1d23"; Rectangle { width: 3; height: parent.height; color: root.signal } }
            Text { id: words; visible: line.plain; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 14; rightMargin: 14; bottomMargin: line.row.kind === "head" ? 7 : 8 } textFormat: Text.PlainText; wrapMode: Text.Wrap; text: line.plain ? line.row.text : ""; color: line.row.kind === "head" ? root.mist : root.fog; font { family: root.face; pixelSize: line.row.kind === "head" ? 18 : 20; weight: line.row.kind === "head" ? Font.Medium : Font.Normal } }
            Rectangle { visible: !line.plain && line.row.tint !== ""; x: 16; anchors.verticalCenter: parent.verticalCenter; width: 9; height: 9; rotation: 45; color: line.row.tint || "transparent"; antialiasing: true }
            Text { id: para; visible: line.row.kind === "para"; anchors { left: parent.left; right: parent.right; leftMargin: 40; rightMargin: 28; verticalCenter: parent.verticalCenter } textFormat: Text.PlainText; wrapMode: Text.Wrap; text: visible ? line.row.text : ""; color: line.lit ? root.paper : root.mist; lineHeight: 1.14; font { family: root.face; pixelSize: 22 } }
            Rectangle { visible: line.row.kind === "para" && line.row.on; x: 16; y: 24; width: 9; height: 9; rotation: 45; color: "#82a9f2"; antialiasing: true }
            Column { visible: !line.plain && line.row.kind !== "para"; anchors { left: parent.left; leftMargin: 40; right: more.left; rightMargin: 16; verticalCenter: parent.verticalCenter } spacing: 2
                Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: line.row.text; color: root.paper; font { family: line.row.kind === "code" ? "JetBrains Mono" : root.face; pixelSize: line.row.kind === "code" ? 48 : 24 } }
                Said { visible: text !== ""; width: parent.width; elide: Text.ElideRight; text: line.row.sub; font.pixelSize: 19 } }
            Row { id: more; visible: !line.plain; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } spacing: 14
                Rectangle { visible: line.row.kind === "slide" || line.row.kind === "meter"; anchors.verticalCenter: parent.verticalCenter; width: 260; height: 6; color: "#2a2c33"; Rectangle { width: parent.width * Math.max(0, Math.min(1, line.row.value)); height: parent.height; color: line.row.kind === "slide" ? root.signal : line.row.tint || root.mist } }
                Said { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: line.row.right; color: root.mist; font { family: "JetBrains Mono"; pixelSize: 19 } }
                Bars { visible: line.row.bars > 0; anchors.verticalCenter: parent.verticalCenter; n: line.row.bars; tint: line.row.tint || root.mist }
                Rectangle { visible: line.row.kind === "switch"; anchors.verticalCenter: parent.verticalCenter; width: 50; height: 26; radius: 13; color: line.row.on ? root.signal : "#2a2c33"; Rectangle { y: 3; x: line.row.on ? 27 : 3; width: 20; height: 20; radius: 10; color: line.row.on ? "black" : root.fog; Behavior on x { NumberAnimation { duration: 110 } } } } }
        }
    }
    Canvas { // a code for a phone's camera
        id: qr; visible: page.coded; anchors { right: parent.right; rightMargin: 30; top: parent.top; topMargin: 84 } width: 336; height: 336; property var rows: station.qr; onRowsChanged: requestPaint(); onPaint: { const c = getContext("2d"), n = rows.length; c.fillStyle = "white"; c.fillRect(0, 0, width, height); if (!n) return; const s = Math.floor(width / n), o = Math.floor((width - s * n) / 2); c.fillStyle = "black"; for (let y = 0; y < n; y++) for (let x = 0; x < rows[y].length; x++) if (rows[y][x] === "1") c.fillRect(o + x * s, o + y * s, s, s) }
    }
    Item { // the sky above, north up: the middle is straight overhead
        visible: page.starry; anchors { right: parent.right; rightMargin: 34; top: parent.top; topMargin: 84 } width: 330; height: 330
        Repeater { model: 3; Rectangle { required property int index; anchors.centerIn: parent; width: 330 * (index + 1) / 3; height: width; radius: width / 2; color: "transparent"; border.color: index === 2 ? root.edge : "#24262c"; antialiasing: true } }
        Repeater { model: [["N", 0, -1], ["E", 1, 0], ["S", 0, 1], ["W", -1, 0]]; Said { required property var modelData; x: 165 + modelData[1] * 180 - width / 2; y: 165 + modelData[2] * 180 - height / 2; text: modelData[0]; font.pixelSize: 14 } }
        Repeater { model: station.sky; Item { required property var modelData; readonly property real r: 165 * (90 - modelData.up) / 90; x: 165 + r * Math.sin(modelData.dir * Math.PI / 180); y: 165 - r * Math.cos(modelData.dir * Math.PI / 180)
            Rectangle { anchors.centerIn: parent; width: 6 + modelData.snr / 4; height: width; rotation: 45; color: modelData.snr >= 20 ? modelData.tint : "transparent"; border.color: modelData.tint; antialiasing: true } Said { x: 10; y: -9; text: modelData.name; font.pixelSize: 12 } } }
    }
}
