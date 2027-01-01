pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Colors, faces and movements of the whole desktop, by night and by day. bin/theme says which, and everything here changes with it at once. The same numbers stand in look/, etc/ and web/: check-theme compares them
Singleton {
    id: t
    property bool light: Quickshell.env("ASTRID_THEME") === "light"      // the variable is for a program without a home of its own, such as the one where you sign in
    FileView { path: Quickshell.env("ASTRID_THEME") ? "" : (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/astrid/theme"; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload(); onLoaded: t.light = text().trim() === "light"; onLoadFailed: t.light = false }

    component Fade: Behavior { ColorAnimation { duration: 180 } }
    property color ground: light ? "#e6e9ef" : "#0b0c10"; Fade on ground { }       // behind everything
    property color sheet: light ? "#fbfcfe" : "#12141a"; Fade on sheet { }         // a window
    property color line: light ? "#ffffff" : "#171a21"; Fade on line { }           // what floats: islands, cards, the Line. Not see-through: over a bright page nothing could be read
    property color raise: light ? "#eceff5" : "#20242e"; Fade on raise { }         // the chosen row, a tile, a field
    property color edge: light ? "#d0d5df" : "#2b303c"; Fade on edge { }
    property color ink: light ? "#171a21" : "#e7e9ef"; Fade on ink { }
    property color soft: light ? "#545c6c" : "#9ba2b3"; Fade on soft { }
    property color faint: light ? "#7c8495" : "#6b7282"; Fade on faint { }
    property color on: light ? "#ffffff" : "#0b0c10"; Fade on on { }               // words on gold or on ink
    property color gold: light ? "#8a6109" : "#e2bd6c"; Fade on gold { }           // Astrid, and what calls
    property color good: light ? "#17774a" : "#7ddf9c"; Fade on good { }
    property color blue: light ? "#2a5bd7" : "#82aaff"; Fade on blue { }
    property color cyan: light ? "#0c7480" : "#6fd3d6"; Fade on cyan { }
    property color violet: light ? "#7540cc" : "#c3a0f5"; Fade on violet { }
    property color rose: light ? "#c02f5a" : "#f27c9c"; Fade on rose { }
    readonly property color glow: light ? "#47c89628" : "#33e2bd6c"                 // around the mark
    readonly property color shadow: light ? "#291c2438" : "#73000000"               // below what floats

    readonly property string face: "Schibsted Grotesk"      // names, and what is read
    readonly property string mono: "JetBrains Mono"         // the voice of the system: states, keys, numbers, what is typed
    readonly property int round: 14; readonly property int panel: 20; readonly property int row: 10
    readonly property var glide: [0.2, 0.9, 0.25, 1, 1, 1]  // 520 ms
}
