import QtQuick
import ".."

// What all cards share: rows below each other, Up and Down like Tab between everything that takes the keyboard, Esc leaves
FocusScope {
    id: card
    default property alias content: col.data
    property string title
    property bool deep: false; signal done(); signal up()      // deep: Esc goes back one page before it leaves
    implicitWidth: 714; implicitHeight: flick.height
    Accessible.role: Accessible.Pane; Accessible.name: title
    function inside(i) { for (; i; i = i.parent) if (i === card) return true; return false }
    function go(forward, from) {
        let i = from ?? (inside(Window.activeFocusItem) ? Window.activeFocusItem : card)
        for (let n = 0; n < 300 && i; n++) { i = i.nextItemInFocusChain(forward); if (i !== card && inside(i)) return i.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    function take() { forceActiveFocus(); const i = Window.activeFocusItem; if (i === card || !inside(i)) go(true) }
    function first() { last = null; go(true, card) }
    property Item last      // when what has the keyboard is hidden or goes away, what was above it gets the keyboard: Qt leaves it on the hidden thing
    readonly property bool lost: visible && !!last && last.activeFocus && !last.visible
    onLostChanged: if (lost) later.start()
    Timer { id: later; interval: 0; onTriggered: card.find() }   // unlike Qt.callLater it goes away together with the card
    function find() { if (lost || Window.activeFocusItem === card) go(!last, last ?? card) }
    function reveal(i) { if (i === card) later.start(); if (!i || i === card || !inside(i)) return; last = i; const y = i.mapToItem(col, 0, 0).y; flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, y < flick.contentY ? y - 40 : y + i.height > flick.contentY + flick.height ? y + i.height + 40 - flick.height : flick.contentY)) }
    onImplicitHeightChanged: if (Window.activeFocusItem === card) later.start()   // the first thing that can take the keyboard came later than the card
    Window.onActiveFocusItemChanged: reveal(Window.activeFocusItem)
    Keys.onUpPressed: go(false); Keys.onDownPressed: go(true); Keys.onLeftPressed: go(false); Keys.onRightPressed: go(true); Keys.onEscapePressed: event => { if (!event.isAutoRepeat) deep ? up() : done() }

    component Say: Text { width: parent?.width ?? 0; topPadding: 6; bottomPadding: 6; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    component Press: Hit {
        x: -10; width: (parent?.width ?? 0) + 20; activeFocusOnTab: true; chosen: activeFocus
        function once(event) { if (!event.isAutoRepeat) pressed() }   // a key held too long must not answer the next question
        Keys.onReturnPressed: event => once(event); Keys.onEnterPressed: event => once(event); Keys.onSpacePressed: event => once(event)
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.NoButton; onEntered: parent.forceActiveFocus(); hoverEnabled: true }
    }
    // Something with an amount: Left and Right, or the mouse on the bar. Enter does what `pressed` says
    component Level: Item {
        id: level
        property alias text: row.text; property alias note: row.note; property real value; property bool off: false; property real least: 0
        signal moved(real to); signal pressed()
        width: parent?.width ?? 0; height: 52; activeFocusOnTab: true
        function set(to) { moved(Math.max(least, Math.min(1, to))) }
        Keys.onLeftPressed: set(Math.round(value * 20 - 1) / 20); Keys.onRightPressed: set(Math.round(value * 20 + 1) / 20)
        function once(event) { if (!event.isAutoRepeat) pressed() }   // a key held too long must not answer the next question
        Keys.onReturnPressed: event => once(event); Keys.onEnterPressed: event => once(event); Keys.onSpacePressed: event => once(event)
        Accessible.role: Accessible.Slider; Accessible.name: text + ", " + note; Accessible.focusable: true
        Accessible.onIncreaseAction: set(value + 0.05); Accessible.onDecreaseAction: set(value - 0.05)
        Rectangle { x: -10; width: parent.width + 20; height: parent.height; radius: Tokens.row; color: level.activeFocus ? Tokens.raise : "transparent" }
        Hit { id: row; x: -10; width: parent.width + 20; onPressed: { level.forceActiveFocus(); level.pressed() } Accessible.ignored: true }
        Rectangle { y: 38; width: parent.width; height: 4; radius: 2; color: level.activeFocus ? Tokens.edge : Tokens.raise
            Rectangle { width: parent.width * Math.min(1, level.value); height: 4; radius: 2; color: level.off ? Tokens.faint : Tokens.gold } }
        MouseArea { y: 31; width: parent.width; height: 18; cursorShape: Qt.PointingHandCursor; onPressed: mouse => { level.forceActiveFocus(); level.set(mouse.x / width) } onPositionChanged: mouse => level.set(mouse.x / width) }
    }

    Flickable {
        id: flick
        x: -10; width: card.width + 20; height: Math.min(col.height, 539); contentHeight: col.height; clip: true; acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds
        Column { id: col; x: 10; width: card.width }
        Rectangle { visible: col.height > flick.height; anchors.right: parent.right; y: flick.contentY + flick.visibleArea.yPosition * flick.height; width: 3; radius: 1.5; height: flick.visibleArea.heightRatio * flick.height; color: Tokens.edge }
    }
}
