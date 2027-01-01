import QtQuick
import ".."

// Choice: one of a few words. Left and Right go through them
Part {
    id: p
    readonly property var options: d.options ?? []; readonly property int at: options.indexOf(d.value)
    readonly property bool wraps: all.one > width - name_.implicitWidth - 24
    implicitHeight: wraps ? 36 + all.height + 6 : 42; activeFocusOnTab: !dead && options.length > 0
    Accessible.role: Accessible.ComboBox; Accessible.name: label + ", " + (d.value ?? instead)
    function pick(i) { if (dead || i < 0 || i >= options.length) return; if (i !== at) card.set(name, options[i]); card.acts(name) }
    Keys.onLeftPressed: pick(at - 1); Keys.onRightPressed: pick(at + 1)
    Rectangle { visible: p.activeFocus; x: -12; width: p.width + 24; height: p.height; radius: Tokens.row; color: Tokens.raise }
    Part.Say { id: name_; height: 42; verticalAlignment: Text.AlignVCenter; text: p.label; font.pixelSize: 15; Accessible.ignored: true }
    Flow {
        id: all
        readonly property real one: { let w = 0; for (const t of p.options) w += Math.ceil(met.advanceWidth(t)) + 22; return w - 22 }
        x: p.wraps ? 0 : p.width - one; y: p.wraps ? 36 : 0; width: p.wraps ? p.width : one + 1; spacing: 22
        Repeater {
            model: p.options.length
            Text {
                required property int index; readonly property bool on: index === p.at
                height: p.wraps ? 32 : 42; verticalAlignment: Text.AlignVCenter; width: Math.min(implicitWidth, all.width); elide: Text.ElideRight
                text: p.options[index] ?? ""; textFormat: Text.PlainText; color: on || over.containsMouse ? Tokens.ink : Tokens.soft; font: met.font
                Rectangle { visible: parent.on; z: -1; anchors.centerIn: parent; width: parent.width + 20; height: 28; radius: 8; color: p.activeFocus ? Tokens.edge : Tokens.raise; border { width: p.activeFocus ? 2 : 0; color: Tokens.gold } }
                Accessible.role: Accessible.RadioButton; Accessible.name: text; Accessible.checked: on; Accessible.onPressAction: p.pick(index)
                MouseArea { id: over; anchors { fill: parent; margins: -8 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: { p.forceActiveFocus(); p.pick(parent.index) } }
            }
        }
    }
    FontMetrics { id: met; font { family: Tokens.face; pixelSize: 15 } }
}
