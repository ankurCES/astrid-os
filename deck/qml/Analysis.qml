import QtQuick

// The Analysis pages (lens.py): one drawing on the left, what it says on the right. The same page for every question.
FocusScope {
    id: page; readonly property var v: lens.view; readonly property real u: root.u; readonly property bool wide: v.fig !== "" && v.fig !== undefined
    Keys.onPressed: e => { const k = { [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Return]: "ok", [Qt.Key_X]: "x" }[e.key]; if (k) { if (lens.key(k)) root.page = "world"; e.accepted = true } }
    Component.onCompleted: lens.open(lens.tab)
    Row { id: tabs; visible: !root.desk; spacing: 8 * page.u; Repeater { model: lens.tabs; Hex { required property var modelData; text: modelData.name; lit: lens.tab === modelData.key; onPressed: lens.open(modelData.key) } } }
    Item { id: head; anchors { left: parent.left; right: parent.right; top: tabs.visible ? tabs.bottom : parent.top; topMargin: tabs.visible ? 22 * page.u : 0 } height: words.height + chips.height + 26 * page.u
        Column { id: words; width: parent.width; spacing: 4 * page.u
            Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: page.v.title || "Reading everything in"; color: root.paper; font { family: root.face; pixelSize: 24 * page.u; weight: Font.Medium } }
            Label { width: parent.width; visible: text !== ""; text: page.v.text || ""; font.pixelSize: 14.5 * page.u; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight } }
        Flow { id: chips; anchors { top: words.bottom; topMargin: 10 * page.u } width: parent.width; spacing: 7 * page.u; Repeater { model: page.v.chips || []; Hex { required property var modelData; text: modelData.name; lit: modelData.lit; onPressed: lens.sift(modelData.key) } } } }

    Item { id: fig; visible: page.wide; anchors { left: parent.left; top: head.bottom; bottom: parent.bottom } width: parent.width * 0.58 - 20 * page.u
        // when: a row for each day, a square for each hour
        Item { visible: page.v.fig === "grid"; anchors.fill: parent; id: grid; readonly property var days: page.v.fig === "grid" ? page.v.days : []; readonly property real gap: 96 * page.u; readonly property real cw: (width - gap) / 24; readonly property real ch: Math.min(38 * page.u, (height - 24 * page.u) / Math.max(days.length, 1))
            Repeater { model: 8; Label { required property int index; x: grid.gap + index * 3 * grid.cw; text: ["12 AM", "3", "6", "9", "12 PM", "3", "6", "9"][index]; font.pixelSize: 11.5 * page.u } }
            Repeater { model: grid.days; Item { id: day; required property var modelData; required property int index; y: 20 * page.u + index * grid.ch; width: grid.width; height: grid.ch
                Label { anchors.verticalCenter: parent.verticalCenter; text: day.modelData.name; font.pixelSize: 12.5 * page.u; color: page.v.cell && page.v.cell[0] === day.modelData.day ? root.paper : root.fog }
                Repeater { model: day.modelData.cells; Rectangle { required property real modelData; required property int index; x: grid.gap + index * grid.cw + 1; y: 1; width: grid.cw - 2; height: grid.ch - 2; color: modelData > 0 ? Qt.alpha(page.v.tint, 0.12 + 0.88 * modelData) : "#101216"
                    Corners { visible: !!page.v.cell && page.v.cell[0] === day.modelData.day && page.v.cell[1] === parent.index; anchors { fill: parent; margins: -3 } tint: root.paper; arm: 7 * page.u; thick: 2 }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: lens.cell(day.modelData.day, parent.index) } } } } }
        }
        // who: every time it was heard, and where
        Item { visible: page.v.fig === "strip"; anchors.fill: parent
            Text { id: who; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: page.v.who || ""; color: root.paper; font { family: root.face; pixelSize: 20 * page.u } }
            Column { id: about; anchors { top: who.bottom; topMargin: 6 * page.u } spacing: 3 * page.u; Repeater { model: page.v.fig === "strip" ? page.v.about || [] : []; Label { required property string modelData; text: modelData; color: root.mist; font.pixelSize: 13.5 * page.u } } }
            Item { id: strip; anchors { top: about.bottom; topMargin: 20 * page.u } width: parent.width; height: 74 * page.u; Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.edge }
                Repeater { model: page.v.spots || []; Rectangle { required property var modelData; x: modelData.f * (strip.width - 3 * page.u); width: 3 * page.u; height: modelData.h * strip.height; y: strip.height - height; color: page.v.tint; opacity: 0.75 } }
                Label { y: strip.height + 4 * page.u; text: page.v.ends ? page.v.ends[0] : ""; font.pixelSize: 11.5 * page.u } Label { anchors.right: parent.right; y: strip.height + 4 * page.u; text: page.v.ends ? page.v.ends[1] : ""; font.pixelSize: 11.5 * page.u } }
            Item { anchors { top: strip.bottom; topMargin: 34 * page.u; bottom: parent.bottom } width: parent.width; id: spread; readonly property real side: Math.min(width, height) - 20 * page.u; visible: side > 60 * page.u; Corners { anchors.centerIn: parent; width: spread.side + 16 * page.u; height: width }
                Repeater { model: page.v.places || []; Rectangle { required property var modelData; x: (spread.width - spread.side) / 2 + modelData.x * spread.side - width / 2; y: (spread.height - spread.side) / 2 + modelData.y * spread.side - height / 2; width: 7 * page.u; height: width; rotation: 45; color: page.v.tint; opacity: 0.7; antialiasing: true } } }
        }
        // on which channel: how many networks, by protection; the line is how much of the time it is in use at home
        Item { visible: page.v.fig === "bars"; anchors.fill: parent; id: bars; readonly property var each: page.v.bars || []; readonly property real bw: width / Math.max(each.length, 1); readonly property real tall: height - 62 * page.u
            Repeater { model: bars.each; Item { id: bar; required property var modelData; required property int index; x: index * bars.bw; width: bars.bw; height: bars.tall
                Rectangle { visible: page.v.at === bar.index; anchors.fill: parent; color: "#14161b" }
                Column { anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } Repeater { model: bar.modelData.parts; Rectangle { required property var modelData; width: Math.max(bars.bw * 0.62, 3); height: Math.max(modelData.h * bars.tall * 0.94, 1); color: modelData.tint } } }
                Rectangle { visible: bar.modelData.line >= 0; y: bars.tall * (1 - bar.modelData.line) - 1; x: bars.bw * 0.08; width: bars.bw * 0.84; height: 2 * page.u; color: root.paper }
                Label { anchors.horizontalCenter: parent.horizontalCenter; y: bars.tall + 5 * page.u; text: bar.modelData.name; visible: bars.bw > 22 * page.u || bar.index % 2 === 0; font.pixelSize: 12 * page.u; color: page.v.at === bar.index ? root.paper : root.fog }
                MouseArea { anchors.fill: parent; onClicked: lens.pick(bar.index) } } }
            Row { anchors.bottom: parent.bottom; spacing: 14 * page.u; Repeater { model: page.v.key || []; Row { required property var modelData; spacing: 6 * page.u; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 8 * page.u; height: width; rotation: 45; color: modelData.tint; antialiasing: true } Label { text: modelData.name; font.pixelSize: 12 * page.u } } } }
        }
        // who talks with whom: your network on the left, the rest of the world on the right
        Item { visible: page.v.fig === "links"; anchors.fill: parent; id: links; readonly property var a: page.v.left || []; readonly property var b: page.v.right || []; readonly property real tall: height - (said.visible ? said.height + 16 * page.u : 0); function ya(i) { return (i + 0.5) * tall / Math.max(a.length, 1) } function yb(i) { return (i + 0.5) * tall / Math.max(b.length, 1) }
            Canvas { id: web; width: parent.width; height: links.tall; property var lines: page.v.lines || []; onLinesChanged: requestPaint(); onWidthChanged: requestPaint(); onHeightChanged: requestPaint(); onPaint: { const g = getContext("2d"); g.reset(); const l = width * 0.33, r = width * 0.62; for (const pass of [false, true]) for (const q of lines) { if (q.lit !== pass) continue; g.strokeStyle = q.tint; g.globalAlpha = q.lit ? 0.95 : 0.22; g.lineWidth = q.w * page.u; g.beginPath(); g.moveTo(l, links.ya(q.a)); g.bezierCurveTo((l + r) / 2, links.ya(q.a), (l + r) / 2, links.yb(q.b), r, links.yb(q.b)); g.stroke() } } }
            Repeater { model: links.a; Label { required property var modelData; required property int index; width: links.width * 0.32; horizontalAlignment: Text.AlignRight; y: links.ya(index) - height / 2; elide: Text.ElideRight; text: modelData.name; color: modelData.lit ? root.paper : root.mist; font.pixelSize: 13 * page.u } }
            Repeater { model: links.b; Label { required property var modelData; required property int index; x: links.width * 0.63; width: links.width * 0.37; y: links.yb(index) - height / 2; elide: Text.ElideMiddle; text: modelData.name; color: modelData.lit ? root.paper : root.fog; font.pixelSize: 12.5 * page.u } }
            Column { id: said; visible: !!page.v.who && page.v.fig === "links"; anchors.bottom: parent.bottom; width: parent.width; spacing: 3 * page.u; Text { textFormat: Text.PlainText; text: page.v.who || ""; color: root.paper; font { family: root.face; pixelSize: 17 * page.u } } Label { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; text: (page.v.fig === "links" ? page.v.about || [] : []).join(";  "); color: root.mist } }
        }
        // the tasks of a Flare
        ListView { visible: page.v.fig === "tasks"; anchors.fill: parent; clip: true; spacing: 12 * page.u; boundsBehavior: Flickable.StopAtBounds; model: page.v.tasks || []; delegate: Row { id: task; required property var modelData; width: ListView.view.width; spacing: 12 * page.u
            Rectangle { y: 5 * page.u; width: 11 * page.u; height: width; rotation: 45; color: task.modelData.done ? "#62e08c" : "transparent"; border.color: task.modelData.done ? "#62e08c" : root.fog; antialiasing: true }
            Column { width: parent.width - 30 * page.u; Label { width: parent.width; wrapMode: Text.Wrap; text: task.modelData.text; color: task.modelData.done ? root.fog : root.paper; font.pixelSize: 16 * page.u } Label { width: parent.width; visible: text !== ""; wrapMode: Text.Wrap; text: task.modelData.note; font.pixelSize: 13 * page.u } } } }
        // what an agent needs to find this app
        Rectangle { visible: page.v.fig === "code"; width: parent.width; height: Math.min(code.implicitHeight + 32 * page.u, parent.height); color: "#0c0d10"; Corners { anchors.fill: parent } Text { id: code; x: 18 * page.u; y: 16 * page.u; width: parent.width - 36 * page.u; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText; text: page.v.code || ""; color: root.mist; font { family: "JetBrains Mono"; pixelSize: 13 * page.u } } }
    }

    Hex { id: show; visible: !!page.v.spot && !root.desk; anchors { right: parent.right; top: head.bottom } text: "Show in the world"; onPressed: if (lens.go()) root.page = "world" }
    ListView { id: list; anchors { left: page.wide ? fig.right : parent.left; leftMargin: page.wide ? 34 * page.u : 0; right: parent.right; top: show.visible ? show.bottom : head.bottom; topMargin: show.visible ? 12 * page.u : 0; bottom: parent.bottom } clip: true; boundsBehavior: Flickable.StopAtBounds; model: page.v.rows || []; property int at: page.v.at === undefined ? -1 : page.v.at; onModelChanged: Qt.callLater(see); function see() { if (at >= 0) positionViewAtIndex(at, ListView.Contain) }
        delegate: Item { id: it; required property var modelData; required property int index; readonly property bool lit: list.at === index; width: ListView.view.width; height: 46 * page.u
            Rectangle { anchors { fill: parent; margins: 1 } color: it.lit ? "#1b1d23" : over.containsMouse ? "#121418" : "transparent"; Rectangle { visible: it.lit; width: 3; height: parent.height; color: root.signal } }
            Rectangle { x: 12 * page.u; anchors.verticalCenter: parent.verticalCenter; width: 7 * page.u; height: width; rotation: 45; color: it.modelData.tint; antialiasing: true }
            Column { anchors { left: parent.left; leftMargin: 30 * page.u; right: more.left; rightMargin: 10 * page.u; verticalCenter: parent.verticalCenter } spacing: 1; Label { width: parent.width; elide: Text.ElideRight; text: it.modelData.name; color: root.paper; font.pixelSize: 15 * page.u } Label { width: parent.width; visible: text !== ""; elide: Text.ElideRight; text: it.modelData.detail; font.pixelSize: 12.5 * page.u } }
            Label { id: more; anchors { right: parent.right; rightMargin: 10 * page.u; verticalCenter: parent.verticalCenter } text: it.modelData.right; color: root.mist }
            Rectangle { visible: it.modelData.value >= 0; anchors { left: parent.left; leftMargin: 30 * page.u; bottom: parent.bottom; bottomMargin: 2 } width: (parent.width - 60 * page.u) * Math.max(it.modelData.value, 0); height: 2; color: it.modelData.tint }
            MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { lens.pick(it.index); if (it.modelData.do) lens.press() } } } }
}
