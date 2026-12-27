import QtQuick

// The uConsole's frame around everything: sections above, what each has on the left, and which key does what below (station.py). Sizes are for a 5-inch screen of 1280 x 720, held in two hands.
Item {
    id: me; readonly property int side: station.wide ? 0 : 300; readonly property bool writing: station.where === "astrid" && station.inside; readonly property bool searching: station.where === "world" && station.kind === "search" && station.inside
    readonly property var names: ({ [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Return]: "ok", [Qt.Key_Enter]: "ok", [Qt.Key_Escape]: "back", [Qt.Key_Tab]: "next", [Qt.Key_Backtab]: "prev" })
    readonly property var letters: ({ [Qt.Key_J]: "ok", [Qt.Key_K]: "back", [Qt.Key_Backspace]: "back", [Qt.Key_U]: "x", [Qt.Key_X]: "x", [Qt.Key_I]: "y", [Qt.Key_Y]: "y", [Qt.Key_Space]: "prev" }) // the buttons send j k u i and Space with the switch on the back in its other position
    function press(e, text) { // true when it was one of ours
        if (e.key >= Qt.Key_F1 && e.key <= Qt.Key_F9) { station.section(e.key - Qt.Key_F1); return true }
        if (e.modifiers & Qt.ControlModifier && (e.key === Qt.Key_X || e.key === Qt.Key_Y)) { station.key(e.key === Qt.Key_X ? "x" : "y"); return true }
        const wait = writing && station.about.choices.length > 0; if (wait && !names[e.key]) station.typing() // a letter meant for a sentence must not answer a question
        const k = names[e.key] || (text || wait ? undefined : letters[e.key]); if (k) { station.key(k); return true }
        if (!text && !wait && e.key >= Qt.Key_1 && e.key <= Qt.Key_9) { station.section(e.key - Qt.Key_1); return true } return false
    }
    function mine() { if (station.prompt.title) entry.forceActiveFocus(); else if (writing && !station.about.choices.length && body.item && body.item.write) body.item.write(); else if (searching) { if (sheet.item) sheet.item.forceActiveFocus() } else keys.forceActiveFocus() }
    Component.onCompleted: mine()
    Connections { target: station; function onTurned() { Qt.callLater(me.mine) } function onPrompted() { Qt.callLater(me.mine) } }
    Item { id: keys; focus: true; Keys.onPressed: e => { e.accepted = me.press(e, false) } }
    Shortcut { sequence: "Escape"; enabled: me.searching; onActivated: station.key("back") } Shortcut { sequence: "Tab"; enabled: me.searching; onActivated: station.key("next") }

    Rectangle { visible: station.where !== "world"; anchors.fill: parent; color: "black"; MouseArea { anchors.fill: parent; onClicked: me.mine() } }

    Rectangle { // sections
        width: parent.width; height: 62; color: "black"; Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#24262c" }
        Item { width: 74; height: parent.height; Image { x: 18; anchors.verticalCenter: parent.verticalCenter; source: "mark.svg"; sourceSize.height: 34; opacity: station.where === "home" ? 1 : 0.6 } Rectangle { visible: station.where === "home"; x: 12; anchors.bottom: parent.bottom; width: 50; height: 3; color: root.signal } MouseArea { anchors.fill: parent; onClicked: station.section(0) } }
        Row { x: 78; height: parent.height; spacing: 0
            Key { anchors.verticalCenter: parent.verticalCenter; text: "Select" } Item { width: 6; height: 1 }
            Repeater { model: station.sections; Item { id: tab; required property string modelData; required property int index; readonly property bool lit: station.chosen === index; visible: index > 0; width: visible ? name.implicitWidth + 28 : 0; height: parent.height
                Text { id: name; anchors.centerIn: parent; text: tab.modelData; color: tab.lit ? root.paper : root.fog; font { family: root.face; pixelSize: 21; weight: tab.lit ? Font.DemiBold : Font.Normal } }
                Rectangle { anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } width: tab.lit ? parent.width - 16 : 0; height: 3; color: root.signal; Behavior on width { NumberAnimation { duration: 120 } } }
                MouseArea { anchors.fill: parent; onClicked: station.section(tab.index) } } }
            Item { width: 6; height: 1 } Key { anchors.verticalCenter: parent.verticalCenter; text: "Start" } }
        Row { anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } spacing: 13; readonly property var b: station.bar; id: how
            Rectangle { anchors.verticalCenter: parent.verticalCenter; visible: how.b.thinking || how.b.asks; width: 11; height: 11; rotation: 45; color: root.signal; antialiasing: true; SequentialAnimation on opacity { running: how.b.thinking; loops: Animation.Infinite; alwaysRunToEnd: true; NumberAnimation { to: 0.25; duration: 500 } NumberAnimation { to: 1; duration: 500 } } }
            Rectangle { visible: how.b.driving; anchors.verticalCenter: parent.verticalCenter; width: 11; height: 11; radius: 6; color: "#62e08c" } Said { visible: how.b.alert !== ""; text: "!"; color: "#f0686c"; font.weight: Font.Bold }
            Said { visible: how.b.module; text: "GPS"; color: how.b.fix ? "#62e08c" : root.edge; font.strikeout: !how.b.fix }
            Bars { anchors.verticalCenter: parent.verticalCenter; n: how.b.wifi; tint: root.mist }
            Said { text: how.b.battery >= 0 ? how.b.battery + "%" + (how.b.charging ? " +" : "") : ""; color: how.b.battery >= 0 && how.b.battery < 15 && !how.b.charging ? "#f0686c" : root.mist }
            Row { spacing: 5; Said { id: hour; text: how.b.clock; color: root.paper; font.pixelSize: 21 } Said { anchors.baseline: hour.baseline; text: how.b.half; font.pixelSize: 14 } } }
    }

    Rectangle { // what this section has
        id: shelf; y: 62; width: me.side; visible: width > 0; height: parent.height - 104; color: "black"; clip: true; Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#24262c" }
        ListView { anchors { fill: parent; topMargin: 10; bottomMargin: 6 } model: station.items; currentIndex: station.item; highlightMoveDuration: 0; onModelChanged: currentIndex = Qt.binding(() => station.item); onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Item { id: one; required property var modelData; required property int index; readonly property bool lit: station.item === index; width: ListView.view.width - 1; height: 74
                Rectangle { anchors { fill: parent; leftMargin: 10; rightMargin: 10; topMargin: 2; bottomMargin: 2 } visible: one.lit; color: station.inside ? "#0c0d10" : "#1b1d23"; Rectangle { width: 3; height: parent.height; color: station.inside ? root.edge : root.signal } }
                Column { anchors { verticalCenter: parent.verticalCenter; left: parent.left; right: parent.right; leftMargin: 28; rightMargin: 20 } spacing: 2
                    Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: one.modelData.name; color: one.lit ? root.paper : root.mist; font { family: root.face; pixelSize: 23; weight: one.lit ? Font.Medium : Font.Normal } }
                    Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: one.modelData.sub; color: root.fog; font { family: root.face; pixelSize: 17 } } } } }
    }

    Loader { id: body; x: me.side; y: 62; width: parent.width - x; height: parent.height - 104; source: station.where === "home" ? "Home.qml" : station.where === "astrid" ? "Chat.qml" : station.where === "world" ? "" : station.kind === "player" ? "Player.qml" : "Board.qml"; onLoaded: me.mine() }

    Rectangle { // which key does what
        y: parent.height - 42; width: parent.width; height: 42; color: "black"; Rectangle { width: parent.width; height: 1; color: "#24262c" }
        Row { id: hints; x: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 22; Repeater { model: station.hints; Row { required property var modelData; spacing: 8; Key { anchors.verticalCenter: parent.verticalCenter; text: modelData[0] } Said { anchors.verticalCenter: parent.verticalCenter; text: modelData[1]; color: root.mist; font.pixelSize: 18 } } } }
        Row { visible: station.bar.loud >= 0; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } spacing: 14; Said { text: "Volume"; color: root.mist; font.pixelSize: 18 } Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 200; height: 6; color: "#2a2c33"; Rectangle { width: parent.width * Math.max(0, station.bar.loud); height: parent.height; color: root.signal } } Said { text: Math.round(station.bar.loud * 100) + "%"; color: root.paper; font { family: "JetBrains Mono"; pixelSize: 18 } } }
        Said { visible: station.bar.loud < 0; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, parent.width - hints.width - 60); elide: Text.ElideRight; text: station.bar.toast; color: root.signal; font.pixelSize: 18; Rectangle { visible: station.bar.voice >= 0; anchors { right: parent.left; rightMargin: 20; verticalCenter: parent.verticalCenter } width: 8 + 16 * Math.max(0, station.bar.voice); height: width; rotation: 45; color: root.signal; antialiasing: true } }
    }

    Rectangle { // one line to type
        visible: !!station.prompt.title; anchors.fill: parent; color: "#d0000000"
        Rectangle { anchors.centerIn: parent; width: 760; height: asked.height + 48; color: "#0c0d10"; Corners { anchors.fill: parent; tint: root.signal; arm: 16; thick: 2 }
            Column { id: asked; x: 28; y: 24; width: parent.width - 56; spacing: 14
                Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: station.prompt.title || ""; color: root.paper; font { family: root.face; pixelSize: 26; weight: Font.Medium } }
                TextInput { id: entry; width: parent.width; color: root.paper; selectionColor: root.edge; font { family: "JetBrains Mono"; pixelSize: 25 } clip: true; echoMode: station.prompt.secret ? TextInput.PasswordEchoOnEdit : TextInput.Normal; Connections { target: station; function onPrompted() { entry.text = station.prompt.value || "" } }
                    Keys.onPressed: e => { if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { const t = text; text = ""; station.typed(t); e.accepted = true } else if (e.key === Qt.Key_Escape) { text = ""; station.key("back"); e.accepted = true } else if (e.key === Qt.Key_Tab) e.accepted = true } }
                Rectangle { width: parent.width; height: 1; color: root.fog }
                Said { visible: text !== ""; width: parent.width; wrapMode: Text.Wrap; text: station.prompt.hint || ""; font.pixelSize: 19 } } }
    }
}
