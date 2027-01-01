import QtQuick
import Quickshell
import ".."

// A card in the middle: a column of 704, longer ones scroll. F2 turns it around
FocusScope {
    id: f
    property var card; property bool back: false
    readonly property int wants: 72 + col.height + 24 + (foot.text ? 50 : 0)
    readonly property real side: Math.max(28, (width - 704) / 2)

    // Lays out everything at once instead of before the next frame, for the height the window will have
    function settle(i) { for (const k of i.children) settle(k); i.forceLayout?.() }

    // ---- the keyboard. Up and Down go like Tab through everything that takes it
    function inside(i) { for (; i; i = i.parent) if (i === f) return true; return false }
    function go(forward) {
        let i = inside(Window.activeFocusItem) ? Window.activeFocusItem : f
        for (let n = 0; n < 500 && i; n++) { i = i.nextItemInFocusChain(forward); if (i !== f && inside(i)) return i.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    function scroll(d) { const at = back ? behind.item.flick : flick; at.contentY = Math.max(0, Math.min(at.contentHeight - at.height, at.contentY + d)) }
    function reveal(item, y, h) { const at = item.mapToItem(col, 0, y).y; flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, at < flick.contentY + 8 ? at - 24 : at + h > flick.contentY + flick.height - 8 ? at + h + 24 - flick.height : flick.contentY)) }
    Window.onActiveFocusItemChanged: { let i = Window.activeFocusItem; for (let k = i; k; k = k.parent) if (k === col) { if (i.height < flick.height) reveal(i, 0, i.height); return } }
    function turn() { back = !back; if (back) behind.item.take(); else source.forceActiveFocus() }
    Keys.onPressed: e => {
        e.accepted = true
        if (e.key === Qt.Key_F2 && !e.isAutoRepeat) turn()
        else if (e.key === Qt.Key_Escape && back && !e.isAutoRepeat) turn()
        else if (e.key === Qt.Key_Z && e.modifiers === Qt.ControlModifier && !e.isAutoRepeat) card.undo()
        else if (e.key === Qt.Key_Up || e.key === Qt.Key_Down) back ? scroll(e.key === Qt.Key_Up ? -60 : 60) : go(e.key === Qt.Key_Down)
        else if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) scroll((e.key === Qt.Key_PageUp ? -1 : 1) * flick.height * 0.9)
        else if (/^[^\x00-\x20\x7f]/.test(e.text) && !back && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier))) { const all = card.flat.filter(n => /^(Field|List)$/.test(card.kind(n))); e.accepted = all.length === 1 && card.slots.find(s => s.name === all[0] && !s.rest)?.part?.begin(e.text) === true }        // where there is one place to type, no key is needed to get there
        else e.accepted = false
    }

    Text { x: f.side; y: 22; width: source.x - x - 24; elide: Text.ElideRight; text: f.card.name; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.face; pixelSize: 21 } Accessible.role: Accessible.Heading; Accessible.name: text }
    Flickable {
        id: flick
        y: 60; width: f.width; height: f.height - y - (foot.text ? 50 : 0); contentHeight: col.height + 12 + 24; clip: contentHeight > height; interactive: contentHeight > height; boundsBehavior: Flickable.StopAtBounds; visible: !f.back; enabled: visible
        Column {
            id: col
            x: f.side; y: 12; width: f.width - 2 * f.side
            Repeater {
                model: ScriptModel { values: f.card.tops }
                Item { required property string modelData; readonly property real gap: f.card.gap(modelData); width: col.width; height: slot.height + gap; Slot { id: slot; name: parent.modelData; card: f.card; y: parent.gap; width: parent.width } }
            }
        }
    }
    Rectangle { visible: flick.visible && flick.contentHeight > flick.height + 1; x: f.width - 6; y: flick.y + flick.visibleArea.yPosition * flick.height; width: 3; radius: 1.5; height: flick.visibleArea.heightRatio * flick.height; color: Tokens.faint }
    Loader { id: behind; active: f.back; visible: f.back; y: 60; width: f.width; height: f.height - y; sourceComponent: Back { card: f.card; side: f.side } }
    Text { id: foot; visible: !f.back && text !== ""; x: f.side; anchors { bottom: parent.bottom; bottomMargin: 18 } width: f.width - 2 * f.side; elide: Text.ElideRight; text: f.card.told[""] || f.card.foot; textFormat: Text.PlainText; color: f.card.byHand ? Tokens.ink : Tokens.soft; font { family: Tokens.face; pixelSize: 13 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    // Last in the order of the keyboard: what the card is for comes first
    Text {
        id: source
        anchors { right: parent.right; rightMargin: f.side } y: 28; text: f.back ? "Card" : "Source"; textFormat: Text.PlainText; color: turn_.containsMouse || activeFocus ? Tokens.gold : Tokens.soft; font { family: Tokens.face; pixelSize: 13 }
        activeFocusOnTab: true; Keys.onReturnPressed: e => { if (!e.isAutoRepeat) f.turn() } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) f.turn() } Keys.onSpacePressed: e => { if (!e.isAutoRepeat) f.turn() }
        Accessible.role: Accessible.Button; Accessible.name: f.back ? "Back to the card" : "Source: how this piece is made"; Accessible.onPressAction: f.turn()
        MouseArea { id: turn_; anchors { fill: parent; margins: -10 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: f.turn() }
    }
}
