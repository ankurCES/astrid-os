import QtQuick

// The pictures this device has taken, one at a time and large. The small screen's keys turn the pages (remote.py).
FocusScope {
    id: page; objectName: "photos"; readonly property var all: deck.pictures.filter(p => p.url).sort((a, b) => b.t - a.t); property int at: 0; readonly property var it: all[Math.min(at, all.length - 1)] || ({}); readonly property string title: all.length ? (Math.min(at, all.length - 1) + 1) + " of " + all.length + ", " + it.when : "No photos yet"
    Keys.onRightPressed: at = Math.min(at + 1, all.length - 1); Keys.onDownPressed: at = Math.min(at + 1, all.length - 1); Keys.onLeftPressed: at = Math.max(at - 1, 0); Keys.onUpPressed: at = Math.max(at - 1, 0)
    Text { visible: !page.all.length; anchors.centerIn: parent; text: deck.loading ? "Reading the map" : "No photos yet. Take some with Camera on the small screen."; color: root.mist; font.family: root.face; font.pixelSize: 22 * root.u }
    Image { id: picture; anchors { left: parent.left; right: parent.right; top: parent.top; bottom: strip.top; bottomMargin: 46 * root.u } source: page.it.url || ""; sourceSize.height: 800; fillMode: Image.PreserveAspectFit; asynchronous: true; opacity: status === Image.Ready ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 160 } } }
    Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: strip.top; bottomMargin: 14 * root.u } visible: page.all.length > 0; text: page.it.when || ""; color: root.paper; font.pixelSize: 17 * root.u }
    ListView { id: strip; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 72 * root.u; orientation: ListView.Horizontal; spacing: 8 * root.u; model: page.all; currentIndex: page.at; highlightMoveDuration: 180; preferredHighlightBegin: width / 2 - 48 * root.u; preferredHighlightEnd: width / 2 + 48 * root.u; highlightRangeMode: ListView.ApplyRange; cacheBuffer: 0; interactive: false
        delegate: Item { id: one; required property var modelData; required property int index; width: 96 * root.u; height: strip.height; Image { anchors.fill: parent; source: one.modelData.url; sourceSize.height: 96; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: one.index === page.at ? 1 : 0.45 } Rectangle { anchors.fill: parent; color: "transparent"; border.color: root.signal; border.width: 2; visible: one.index === page.at } } }
}
