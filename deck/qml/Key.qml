import QtQuick

// A key or button of the device, as it is printed there.
Rectangle { property alias text: t.text; width: Math.max(t.implicitWidth + 14, 26); height: 26; radius: width > 30 ? 6 : 13; color: "transparent"; border.color: root.edge; Text { id: t; anchors.centerIn: parent; textFormat: Text.PlainText; color: root.mist; font { family: root.face; pixelSize: 14; weight: Font.Medium } } }
