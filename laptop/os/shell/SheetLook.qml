import QtQuick
import Quickshell

// One thing to look at, as large as there is room: a picture, or the first lines of a text
Item {
    id: l
    property var look: ({}); readonly property string file: look.file || ""
    Image {
        anchors.centerIn: parent; source: l.file ? "file://" + l.file.split("/").map(encodeURIComponent).join("/") : ""; asynchronous: true; cache: false; autoTransform: true; fillMode: Image.PreserveAspectFit; mipmap: true
        width: Math.min(l.width, l.look.w || implicitWidth || l.width); height: Math.min(l.height, l.look.h || implicitHeight || l.height); sourceSize: Qt.size(l.width * 2, l.height * 2)
        Accessible.role: Accessible.Graphic
        Text { anchors.centerIn: parent; visible: parent.status === Image.Error; text: "This picture could not be opened"; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
    }
    Text { visible: !l.file; anchors.fill: parent; anchors.margins: 10; clip: true; text: l.look.text ?? ""; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 14 } lineHeight: 24; lineHeightMode: Text.FixedHeight }
}
