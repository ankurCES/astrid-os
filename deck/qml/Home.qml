import QtQuick

// Where the uConsole starts, and where back always leads: the time and how things stand on the left, everything it can do on the right.
Item {
    id: home; readonly property var h: station.home
    Column { x: 32; y: 26; width: 316
        Row { spacing: 10; Text { id: hour; text: station.bar.clock; color: root.paper; font { family: root.face; pixelSize: 104; weight: Font.Light; letterSpacing: -4 } } Said { anchors { baseline: hour.baseline } text: station.bar.half; font.pixelSize: 24 } }
        Said { text: home.h.date; color: root.mist; font.pixelSize: 23 }
        Item { width: 1; height: 34 }
        Repeater { model: home.h.lines; Row { id: one; required property var modelData; spacing: 14; height: 42; Rectangle { y: 9; width: 9; height: 9; rotation: 45; color: one.modelData.tint; antialiasing: true } Said { width: 290; elide: Text.ElideRight; text: one.modelData.t; color: root.mist; font.pixelSize: 20 } } }
    }
    Grid { id: grid; x: 380; y: 16; columns: 5; spacing: 8; readonly property real w: (home.width - x - 20 - 32) / 5; readonly property real t: (home.height - 32 - 24) / 4
        Repeater { model: station.tiles; Item { id: tile; required property var modelData; required property int index; readonly property bool lit: station.tiled === index; width: grid.w; height: grid.t
            Rectangle { anchors.fill: parent; color: tile.lit ? "#1b1d23" : "#0c0d10" } Corners { visible: tile.lit; anchors.fill: parent; tint: root.signal; arm: 18; thick: 2.5 }
            Glyph { x: 18; y: 18; size: 38; name: tile.modelData.key; tint: tile.modelData.on ? "#62e08c" : tile.lit ? root.signal : root.mist }
            Text { x: 18; anchors { bottom: parent.bottom; bottomMargin: 36 } width: parent.width - 28; elide: Text.ElideRight; text: tile.modelData.name; color: root.paper; font { family: root.face; pixelSize: 23; weight: Font.Medium } }
            Said { x: 18; anchors { bottom: parent.bottom; bottomMargin: 13 } width: parent.width - 28; elide: Text.ElideRight; text: tile.modelData.sub; color: tile.modelData.on ? "#62e08c" : root.fog; font.pixelSize: 17 }
            MouseArea { anchors.fill: parent; onClicked: station.press_tile(tile.index) } } }
    }
}
