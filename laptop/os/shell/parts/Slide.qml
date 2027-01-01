import QtQuick
import ".."

// Slider: Left and Right, or the mouse on the bar
Part {
    id: p
    readonly property real from: d.from ?? 0; readonly property real to: d.to ?? 100; readonly property real now: typeof d.value === "number" ? d.value : from; readonly property real one: d.step ?? 1
    implicitHeight: 52; activeFocusOnTab: !dead
    Accessible.role: Accessible.Slider; Accessible.name: label + ", " + value; Accessible.focusable: true; Accessible.onIncreaseAction: set(now + 5 * one, true); Accessible.onDecreaseAction: set(now - 5 * one, true)
    readonly property string value: d.words ?? String(d.value ?? "")
    function set(v, done) { if (dead) return; v = Math.round(Math.max(Math.min(from, to), Math.min(Math.max(from, to), v)) / one) * one; v = Number(v.toFixed(6)); if (v !== d.value) card.set(name, v); if (done) card.acts(name) }
    Keys.onLeftPressed: set(now - one, true); Keys.onRightPressed: set(now + one, true)
    Rectangle { visible: p.activeFocus; x: -12; width: p.width + 24; height: p.height; radius: Tokens.row; color: Tokens.raise }
    Part.Line { label: p.label; value: typeof p.d.value === "number" ? p.value : p.instead; tone: typeof p.d.value === "number" ? Tokens.ink : Tokens.soft; numbers: typeof p.d.value === "number" }
    Rectangle { y: 38; width: p.width; height: 6; radius: 3; color: Tokens.edge
        Rectangle { id: fill; width: parent.width * Math.max(0, Math.min(1, (p.now - p.from) / (p.to - p.from || 1))); height: 6; radius: 3; color: Tokens.gold } }
    Rectangle { x: Math.max(0, Math.min(p.width - width, fill.width - width / 2)); y: 41 - height / 2; width: p.activeFocus ? 20 : 16; height: width; radius: width / 2; color: Tokens.ink; border { width: p.activeFocus ? 4 : 2; color: p.activeFocus ? Tokens.gold : Tokens.sheet } }
    MouseArea { y: 26; x: -8; width: p.width + 16; height: 26; cursorShape: Qt.PointingHandCursor; preventStealing: true; function to(e, done) { p.set(p.from + (e.x - 8) / p.width * (p.to - p.from), done) } onPressed: e => { p.forceActiveFocus(); to(e, false) } onPositionChanged: e => to(e, false); onReleased: e => to(e, true) }
}
