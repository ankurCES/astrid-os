import QtQuick

// The conversation with the assistant that runs this machine. Each command it wants to run is a step you can see, with where it runs; what changes something waits for your yes.
Item {
    id: chat; readonly property var a: station.about; readonly property bool asks: a.choices.length > 0; function write() { say.forceActiveFocus() } function begin() { if (station.draft && say.text === "") { say.text = station.draft; say.cursorPosition = say.text.length } } Component.onCompleted: begin(); onAsksChanged: Qt.callLater(shell.item.mine)
    readonly property var where: ({ look: "only looks", lab: "lab", desk: "on the screen", root: "as root" }); readonly property var tints: ({ run: root.signal, ask: root.signal, done: "#62e08c", failed: "#f0686c", no: root.edge, stopped: root.edge })
    Column { visible: list.count === 0; x: 40; y: 60; width: parent.width - 80; spacing: 16
        Text { text: chat.a.state === "off" ? "The assistant is starting" : chat.a.ready ? "What should I do?" : "The assistant needs a key for its model"; color: root.paper; font { family: root.face; pixelSize: 36; weight: Font.Medium } }
        Said { width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 19; lineHeight: 1.25; text: chat.a.ready || chat.a.state === "off" ? "I can run this machine: find out what is plugged in, work out how a Bluetooth device is controlled, look after your network, flash a board, or search what was collected. Before I change something, I ask." : "Open System, Assistant, and enter it there." }
        Repeater { model: chat.a.ready ? ["What is plugged in, and what can I do with it?", "Find my desk lamp over Bluetooth and make buttons for it", "Which open networks did I pass this week?"] : []; Row { required property string modelData; spacing: 14; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; rotation: 45; color: root.edge } Said { text: modelData; color: root.mist; font.pixelSize: 19 } } }
    }
    ListView {
        id: list; x: 28; y: 8; width: parent.width - 56; height: parent.height - y - foot.height; clip: true; spacing: 12; model: station.words; cacheBuffer: 600; topMargin: 8; bottomMargin: 10; property int at: chat.a.point; onAtChanged: at >= 0 ? positionViewAtIndex(at, ListView.Contain) : end(); onContentHeightChanged: if (at < 0) Qt.callLater(end); onHeightChanged: if (at < 0) Qt.callLater(end); function end() { positionViewAtEnd() }
        delegate: Item {
            id: it; required property var row; required property int index; readonly property bool step: row.kind === "step"; readonly property bool lit: chat.a.point === index; width: ListView.view.width; height: step ? work.height : words.height
            Rectangle { visible: it.lit; x: -14; width: 3; height: parent.height; color: root.signal }
            Row { id: words; visible: !it.step; spacing: 14
                Rectangle { y: 11; width: 9; height: 9; rotation: 45; color: it.row.kind === "you" ? "transparent" : it.row.kind === "note" ? root.edge : root.signal; border.color: it.row.kind === "you" ? root.fog : color; antialiasing: true }
                Text { width: list.width - 40; wrapMode: Text.Wrap; textFormat: it.row.kind === "astrid" ? Text.StyledText : Text.PlainText; text: it.step ? "" : it.row.text; color: it.row.kind === "you" ? root.mist : it.row.kind === "note" ? root.fog : root.paper; font { family: root.face; pixelSize: 23 } lineHeight: 1.18 } }
            Column { id: work; visible: it.step; x: 23; width: list.width - 40; spacing: 6
                Item { width: parent.width; height: 29; Rectangle { x: -22; y: 10; width: 8; height: 8; radius: 4; color: chat.tints[it.row.state] || root.edge; SequentialAnimation on opacity { running: it.row.state === "run"; loops: Animation.Infinite; alwaysRunToEnd: true; NumberAnimation { to: 0.25; duration: 450 } NumberAnimation { to: 1; duration: 450 } } }
                    Said { width: parent.width - tail.width - 20; elide: Text.ElideRight; text: it.row.text; color: it.row.state === "no" || it.row.state === "stopped" ? root.fog : root.mist; font.pixelSize: 20 }
                    Said { id: tail; anchors.right: parent.right; font.pixelSize: 17; color: it.row.where === "root" ? root.signal : root.fog; text: (chat.where[it.row.where] || "") + ({ no: ", you said no", failed: ", failed", stopped: ", stopped" }[it.row.state] || (it.row.secs >= 1 ? ", " + it.row.secs.toFixed(0) + " s" : "")) } }
                Rectangle { visible: it.row.open; width: parent.width; height: said.height + 20; color: "#0c0d10"; border.color: "#24262c"
                    Column { id: said; x: 12; y: 10; width: parent.width - 24; spacing: 6
                        Text { width: parent.width; wrapMode: Text.WrapAnywhere; maximumLineCount: it.row.state === "ask" ? 12 : 8; elide: Text.ElideRight; textFormat: Text.PlainText; text: it.row.command; color: root.paper; font { family: "JetBrains Mono"; pixelSize: 17 } }
                        Text { visible: text !== ""; width: parent.width; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText; text: it.row.out; color: root.fog; font { family: "JetBrains Mono"; pixelSize: 16 } } } } }
        }
    }
    Item { id: foot; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: chat.asks ? 116 : 62
        Rectangle { width: parent.width; height: 1; color: "#24262c" }
        Column { visible: chat.asks; x: 28; y: 14; spacing: 12
            Said { text: "Shall this run?"; color: root.paper; font { pixelSize: 24; weight: Font.Medium } }
            Row { spacing: 10; Repeater { model: chat.a.choices; Rectangle { required property string modelData; required property int index; readonly property bool lit: chat.a.choice === index; width: c.implicitWidth + 36; height: 42; color: lit ? root.signal : "#16181d"; border.color: lit ? root.signal : root.edge; Text { id: c; anchors.centerIn: parent; text: modelData; color: parent.lit ? "black" : root.mist; font { family: root.face; pixelSize: 20; weight: Font.Medium } } } } } }
        TextInput { id: say; visible: !chat.asks; x: 51; width: parent.width - 80; anchors.verticalCenter: parent.verticalCenter; color: root.paper; selectionColor: root.edge; clip: true; font { family: root.face; pixelSize: 24 } maximumLength: 4000; activeFocusOnTab: false
            onTextEdited: station.typing(); Connections { target: station; function onTurned() { chat.begin() } }
            Keys.onPressed: e => { const enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter; if (enter && text.trim()) { station.send(text); text = ""; e.accepted = true } else if (text === "" && (e.key === Qt.Key_Space || e.key === Qt.Key_Backspace)) { if (!e.isAutoRepeat) station.key(e.key === Qt.Key_Space ? "prev" : "back"); e.accepted = true } else if ((e.key === Qt.Key_Left || e.key === Qt.Key_Right) && text !== "") e.accepted = false; else e.accepted = shell.item.press(e, true) }
            Said { visible: say.text === ""; anchors.verticalCenter: parent.verticalCenter; text: chat.a.state === "idle" || chat.a.state === "off" ? "Write to Astrid" : "Add something while it works"; color: root.edge; font.pixelSize: 24 } }
        Rectangle { visible: !chat.asks; x: 28; anchors.verticalCenter: parent.verticalCenter; width: 9; height: 9; rotation: 45; color: root.signal; antialiasing: true }
    }
}
