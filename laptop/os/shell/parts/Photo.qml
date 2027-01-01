import QtQuick
import ".."

// Picture: a file of yours, as large as the card allows and never larger than it is
Part {
    id: p
    readonly property real ratio: im.implicitWidth > 0 ? im.implicitHeight / im.implicitWidth : 0.6
    implicitHeight: im.status === Image.Ready ? Math.round(Math.min(480, Math.min(width, im.implicitWidth) * ratio)) : 44
    Image {
        id: im
        anchors.fill: parent; visible: status === Image.Ready && !p.instead; asynchronous: true; cache: false; autoTransform: true; fillMode: Image.PreserveAspectFit; horizontalAlignment: Image.AlignLeft
        source: p.d.file && !p.instead ? p.card.url(p.d.file) : ""; sourceSize: Qt.size(1408, 1408)
        Accessible.role: Accessible.Graphic; Accessible.name: "Picture " + (p.d.file ?? "").replace(/.*\//, "")
    }
    Part.Say { visible: !im.visible; width: p.width; height: 44; verticalAlignment: Text.AlignVCenter; font.pixelSize: 15; text: p.instead || (im.status === Image.Error ? "This picture can not be shown" : "") }
}
