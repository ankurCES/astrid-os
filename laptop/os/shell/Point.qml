import QtQuick
import Quickshell
import Quickshell.Wayland

// What `desk show` points at: a gold frame over the window. It takes no press, and it goes after 5 seconds, or as soon as the window moves or another one is in front
PanelWindow {
    id: p
    property var at: null
    readonly property string place: JSON.stringify([Niri.focused, Niri.field?.distance, Niri.at?.things.find(t => t.id === Niri.focused)?.rect])
    onPlaceChanged: at = null
    Timer { id: over; interval: 5000; onTriggered: p.at = null }
    // "X Y WIDTH HEIGHT", on the screen with the keyboard
    function show(what) {
        const m = /^(-?\d+) (-?\d+) (\d+) (\d+)$/.exec(what), on = Quickshell.screens.find(s => s.name === Niri.output); if (!m || !on) return false
        const [x, y, w, h] = m.slice(1).map(Number), left = Math.max(0, x - 5), top = Math.max(0, y - 5), right = Math.min(on.width, x + w + 5), bottom = Math.min(on.height, y + h + 5)
        if (right - left < 12 || bottom - top < 12) return false
        screen = on; at = { x: left, y: top, w: right - left, h: bottom - top }; over.restart(); return true
    }
    visible: at !== null; color: "transparent"; exclusionMode: ExclusionMode.Ignore; mask: Region {}
    anchors { top: true; left: true } margins { left: p.at?.x ?? 0; top: p.at?.y ?? 0 } implicitWidth: at?.w ?? 1; implicitHeight: at?.h ?? 1
    WlrLayershell.namespace: "astrid-point"; WlrLayershell.layer: WlrLayer.Overlay
    // The dark line keeps it to be seen on a window of any color
    Rectangle { anchors.fill: parent; color: "transparent"; border { width: 4; color: Tokens.ground } }
    Rectangle { anchors { fill: parent; margins: 1 } color: "transparent"; border { width: 2; color: Tokens.gold } }
}
