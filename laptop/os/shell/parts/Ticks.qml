import QtQuick
import ".."

// List: things to tick, and a line to add one
Part {
    id: p
    readonly property var rows: d.rows ?? []; property int chosen: 0
    implicitHeight: all.y + all.height + 40
    function tick(i) { if (!dead && rows[i]) card.set(name, rows.map((r, k) => k === i ? { words: r.words, done: !r.done } : r)) }
    function begin(t) { if (dead) return false; entry.input.forceActiveFocus(); entry.text = t; return true }
    function add() { const t = entry.text.trim(); if (t) card.set(name, rows.concat([{ words: t.slice(0, 200), done: false }])); entry.text = "" }
    Part.Say { id: head; visible: p.label !== ""; height: visible ? 28 : 0; text: p.label; Accessible.ignored: true }
    Item {
        id: all
        y: head.height; width: p.width; height: p.rows.length * 34; activeFocusOnTab: p.rows.length > 0 && !p.dead
        function step(e, by) { const to = p.chosen + by; if (to < 0 || to >= p.rows.length) { e.accepted = false; return } p.chosen = to; p.card.reveal(p, y + to * 34, 34) }
        Keys.onUpPressed: e => step(e, -1); Keys.onDownPressed: e => step(e, 1); Keys.onSpacePressed: e => { if (!e.isAutoRepeat) p.tick(p.chosen) } Keys.onReturnPressed: e => { if (!e.isAutoRepeat) p.tick(p.chosen) } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) p.tick(p.chosen) }
        Accessible.role: Accessible.List; Accessible.name: p.label || p.card.title
        Repeater {
            model: p.rows.length
            Rectangle {
                id: row
                required property int index; readonly property var r: p.rows[index] ?? ({ words: "", done: false }); readonly property bool on: over.containsMouse || all.activeFocus && p.chosen === index
                x: -12; y: index * 34; width: p.width + 24; height: 34; radius: Tokens.row; color: on ? Tokens.raise : "transparent"; border { width: all.activeFocus && p.chosen === index ? 2 : 0; color: Tokens.gold }
                Accessible.role: Accessible.CheckBox; Accessible.name: r.words; Accessible.checked: r.done; Accessible.onToggleAction: p.tick(index); Accessible.onPressAction: p.tick(index)
                Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 17; height: 17; radius: 5; color: row.r.done ? Tokens.good : "transparent"; border { width: row.r.done ? 0 : 1.5; color: Tokens.soft } Text { visible: row.r.done; anchors.centerIn: parent; text: "✓"; textFormat: Text.PlainText; color: Tokens.on; font { family: Tokens.mono; pixelSize: 13; weight: 700 } } }
                Part.Say { anchors { left: parent.left; leftMargin: 40; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: row.r.words; color: row.r.done ? Tokens.soft : Tokens.ink; font { pixelSize: 15; strikeout: row.r.done } Accessible.ignored: true }
                MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: { p.chosen = row.index; all.forceActiveFocus() } onClicked: p.tick(row.index) }
            }
        }
    }
    Entry { id: entry; y: all.y + all.height + 4; width: p.width; hint: "Add"; enabled: !p.dead; input.maximumLength: 200; onDone: p.add() }
    Component.onCompleted: (rows.length ? all : entry.input).focus = true       // once: the first thing you add must not take the keyboard from where you type the second
}
