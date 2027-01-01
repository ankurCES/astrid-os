import QtQuick
import QtQuick.Effects

// The light that the mark gives: soft, and brighter when it calls
RectangularShadow {
    property bool lit: false
    anchors.centerIn: parent; width: 44; height: 10; radius: 5; blur: 46; spread: lit ? 7 : 2; color: Tokens.glow
    Behavior on spread { NumberAnimation { duration: 300 } }
}
