pragma Singleton
import QtQuick
import Quickshell

// Colors, faces and movements of the whole desktop, as in ../../concept
Singleton {
    readonly property color ink: "#f2f1ee"
    readonly property color soft: "#9b9aa3"
    readonly property color faint: "#787781"
    readonly property color ground: "#070709"
    readonly property color sheet: "#111116"
    readonly property color raise: "#1a1a21"
    readonly property color edge: "#26262f"
    readonly property color gold: "#d8b56a"
    readonly property color good: "#5fe08f"
    readonly property color blue: "#8fb0ff"
    readonly property color rose: "#f07a9a"
    readonly property color line: "#0d0d12"      // not see-through: over a bright page the chosen row could not be told from the others
    readonly property string face: "Schibsted Grotesk"
    readonly property string mono: "JetBrains Mono"
    readonly property var glide: [0.2, 0.9, 0.25, 1, 1, 1]  // 520 ms
}
