import QtQuick

// One thing in full, inside four corners, with where it can take you.
Item {
    id: facts; property var it: mind.chosen; visible: it.name !== undefined; height: all.implicitHeight + 40 * root.u
    Corners { anchors.fill: parent }
    Column { id: all; x: 22 * root.u; y: 20 * root.u; width: parent.width - 44 * root.u; spacing: 7 * root.u
        Row { spacing: 9 * root.u; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 8 * root.u; height: width; rotation: 45; color: facts.it.tint || "white"; antialiasing: true } Label { text: ({ wifi: "Wi-Fi network", cell: "Mobile tower", device: "Bluetooth device", sound: "Sound", moment: "Moment", photo: "Photo", words: "Words", camera: "Camera event" })[facts.it.kind] || ""; color: root.mist } }
        Text { width: parent.width; textFormat: Text.PlainText; text: facts.it.name || ""; color: root.paper; font.family: root.face; font.pixelSize: 26 * root.u; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight }
        Label { width: parent.width; text: facts.it.detail || ""; visible: text !== ""; color: root.mist; font.pixelSize: 15 * root.u; wrapMode: Text.Wrap; lineHeight: 1.25 }
        Label { width: parent.width; text: [facts.it.when, facts.it.where, facts.it.away >= 0 ? facts.it.away + " m away" : ""].filter(Boolean).join(", "); font.pixelSize: 14 * root.u; wrapMode: Text.Wrap }
        Image { visible: source != ""; width: parent.width; height: visible ? width * 9 / 16 : 0; fillMode: Image.PreserveAspectFit; asynchronous: true; source: facts.it.picture || "" }
        Item { width: 1; height: 6 * root.u }
        Row { spacing: 8 * root.u; visible: !root.projecting || root.touching || root.page === "explore"
            Hex { text: "Show in the world"; visible: facts.it.kind !== "camera"; onPressed: { mind.world_(facts.it.j); root.page = "world" } }
            Hex { text: "More like this"; onPressed: { const j = facts.it.j; root.page = "search"; mind.like(j) } } }
    }
}
