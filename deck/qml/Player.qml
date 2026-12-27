import QtQuick

// What is playing, and nothing else: the arrow keys and A do everything here (deck/play.py).
Item {
    id: me; readonly property var p: station.play
    Item { id: art; x: 56; anchors.verticalCenter: parent.verticalCenter; width: 420; height: 420
        Rectangle { anchors.fill: parent; color: "#0c0d10" } Glyph { visible: cover.status !== Image.Ready; anchors.centerIn: parent; size: 120; name: "music"; tint: root.edge }
        Image { id: cover; anchors.fill: parent; source: me.p.cover; sourceSize.width: 420; fillMode: Image.PreserveAspectCrop; asynchronous: true; clip: true; opacity: me.p.playing ? 1 : 0.55; Behavior on opacity { NumberAnimation { duration: 160 } } }
        Corners { anchors { fill: parent; margins: -12 } tint: me.p.playing ? root.signal : root.edge; arm: 26; thick: 2.5 } }
    Column { id: about; anchors { left: art.right; leftMargin: 64; right: parent.right; rightMargin: 56; top: art.top } spacing: 10
        Text { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText; text: me.p.title; color: root.paper; font { family: root.face; pixelSize: 40; weight: Font.Medium; letterSpacing: -0.6 } lineHeight: 0.98 }
        Said { width: parent.width; elide: Text.ElideRight; text: me.p.artist; color: root.mist; font.pixelSize: 24 } }
    Column { anchors { left: about.left; right: about.right; bottom: art.bottom } spacing: 0
        Item { width: parent.width; height: 30; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 6; color: "#2a2c33" } Rectangle { id: done; anchors.verticalCenter: parent.verticalCenter; width: me.p.long ? parent.width * Math.min(1, me.p.at / me.p.long) : 0; height: 6; color: root.signal } Rectangle { x: done.width - 7; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; rotation: 45; color: root.signal; antialiasing: true } }
        Item { width: parent.width; height: 44; Said { text: me.p.was; color: root.paper; font { family: "JetBrains Mono"; pixelSize: 21 } } Said { anchors.right: parent.right; text: me.p.end; font { family: "JetBrains Mono"; pixelSize: 21 } }
            Item { anchors.horizontalCenter: parent.horizontalCenter; width: 28; height: 28; Row { visible: me.p.playing; anchors.centerIn: parent; spacing: 7; Repeater { model: 2; Rectangle { width: 6; height: 24; color: root.signal } } } Canvas { visible: !me.p.playing; anchors.fill: parent; onPaint: { const c = getContext("2d"); c.fillStyle = root.signal; c.beginPath(); c.moveTo(5, 2); c.lineTo(26, 14); c.lineTo(5, 26); c.closePath(); c.fill() } } } }
        Row { height: 52; spacing: 18; Said { anchors.verticalCenter: parent.verticalCenter; text: "Volume"; font.pixelSize: 20 } Row { anchors.verticalCenter: parent.verticalCenter; spacing: 5; Repeater { model: 20; Rectangle { required property int index; width: 9; height: 20; color: index < Math.round(me.p.volume * 20) ? root.paper : "#2a2c33" } } } Said { anchors.verticalCenter: parent.verticalCenter; text: me.p.loud; color: root.mist; font { family: "JetBrains Mono"; pixelSize: 20 } } }
        Item { width: 1; height: 10 }
        Said { visible: me.p.next.length > 0; text: "Up next"; font.pixelSize: 18; height: 30 }
        Repeater { model: me.p.next.slice(0, 2); Text { required property var modelData; width: about.width; height: 32; elide: Text.ElideRight; textFormat: Text.PlainText; text: modelData.title + (modelData.artist ? ", " + modelData.artist : ""); color: root.mist; font { family: root.face; pixelSize: 21 } } } }
}
