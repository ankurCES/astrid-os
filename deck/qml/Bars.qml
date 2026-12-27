import QtQuick

// How strong something is heard, from one bar to four.
Row { id: b; property int n: 0; property color tint: "white"; spacing: 3; height: 18; Repeater { model: 4; Rectangle { required property int index; anchors.bottom: parent.bottom; width: 5; height: 6 + index * 4; color: index < b.n ? b.tint : "#2a2c33" } } }
