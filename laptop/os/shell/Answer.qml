import QtQuick
import Quickshell
import "cards"   // Quickshell knows a folder, and so Card.qml for the cards in it, only when a file imports it

// Astrid in the Line: the question, what she does, what she says, what she needs from you. What is true is in Core
FocusScope {
    id: a
    readonly property string question: Core.question
    readonly property bool busy: Core.busy && !Core.aside      // while a piece is put right nobody has to wait
    readonly property bool pending: wish !== null
    readonly property string doing: wish?.id ? wish.words : Core.doing
    property real most: 640          // no higher than this; the conversation scrolls
    property bool alone: false       // a question opened the Line: then only that question, or it would cover the card it is about
    signal done()
    function ask(text) { Core.ask(text); body.stay = true; take() }
    function stop() { Core.stop() }
    function take() { if (wish?.needs) place.take(); else if (card.item) card.item.take(); else say.take() }

    property string extra; property bool details: false; property Item marked: null
    readonly property string shown: extra || (Core.held && Core.known && !Core.ready ? "model" : "")   // a card in place of the conversation
    readonly property var wish: Core.asks[0] ?? News.asks[0] ?? Keeper.asks[0] ?? null      // a command of hers, or something that a sheet or a piece may not do without you
    readonly property string wishId: wish ? wish.id ?? wish.session + " " + wish.nonce : ""
    function allow(yes, always) { if (!wish.id) return Core.allow(yes); if (yes && wish.needs && !place.text.trim()) return place.take(); tried = place.text.trim(); place.text = ""; if (News.asks.includes(wish)) News.answer(wish.id, yes); else Keeper.answer(wish.id, yes, always, tried) }
    property string tried        // the last town. One that was not found is there to be put right
    // The piece that this turn made or changed. With nothing typed Enter brings it here
    readonly property string piece: Keeper.last(Core.turn); readonly property string state_: Keeper.states[piece] ?? ""
    readonly property bool near: piece !== "" && !wish && state_ !== "undrawable" && !say.text.trim()
    property string undone       // the turn whose change was taken back
    property bool armed: false        // a button that has just appeared under the pointer or a key on its way must not count as a yes
    onWishIdChanged: { if (tried && wish?.needs && wish.words.startsWith("No town called " + tried.slice(0, 40))) place.text = tried; armed = false; if (wishId) arm.restart(); if (activeFocus) take() }   // nor may "Allow" keep the keyboard for the next question
    onVisibleChanged: if (visible && wishId) { armed = false; arm.restart() }      // also one that came while nobody saw it
    onShownChanged: Qt.callLater(find)
    // A button or row that had the keyboard may be gone: then the text gets it, so that no key acts on what nobody sees
    readonly property Item keys: Window.activeFocusItem
    readonly property bool lost: visible && activeFocus && (keys === a || !keys?.visible)
    onLostChanged: if (lost) Qt.callLater(find)
    function find() { if (visible) take() }      // hidden, it must not take the keyboard from what is there instead
    Timer { id: arm; interval: 700; onTriggered: a.armed = true }
    Timer { id: twice; interval: 2000 }
    Timer { id: calm; interval: 700 }     // a second press on "Stop" must not hit the "New" that takes its place
    onBusyChanged: if (!busy) calm.restart()

    readonly property string typed: say.text || place.text
    property int at: 0; property string draft
    function recall(step) {
        const all = Core.past.map(t => t.question).concat(Core.question || [])
        if (at > all.length || (step < 0 && !say.text)) at = all.length
        if (at === all.length) draft = say.text
        at = Math.max(0, Math.min(all.length, at + step)); say.text = at === all.length ? draft : all[at]
    }
    function send() { if (near && !busy && state_ === "unfinished") return ask("Go on"); if (near) { Keeper.open(piece); return done() } if (!say.text.trim()) return; const text = say.text; say.text = ""; draft = ""; at = 1e9; ask(text) }
    function back() { if (Core.held) { say.text = Core.held; Core.stop() } extra = "" }   // what could not be sent goes back to where it was typed
    function renew() { if (!busy) { Core.renew(); say.take() } }
    implicitHeight: (shown ? cardBox.height : body.height + foot.height) + (wish ? wishBox.height : 0)
    Accessible.role: Accessible.Pane; Accessible.name: "Astrid"

    // Before whatever has the keyboard, also a card or another button
    Shortcut { sequences: ["Ctrl+Return", "Ctrl+Enter"]; enabled: a.visible && !!a.wish; autoRepeat: false; onActivated: if (a.armed) a.allow(true) }
    Shortcut { sequence: "Esc"; enabled: a.visible && !!a.wish; autoRepeat: false; onActivated: a.allow(false) }
    Component.onCompleted: say.input.Keys.forwardTo = [a]   // so that these come before the field's own keys
    Keys.onPressed: event => {
        const ctrl = event.modifiers & Qt.ControlModifier, k = event.key
        event.accepted = true
        if (k === Qt.Key_Escape) {
            if (event.isAutoRepeat) return
            if (a.shown || Core.held) a.back()
            else if (!a.busy) a.done()
            else if (twice.running) { twice.stop(); Core.stop() } else twice.start()
        }
        else if (ctrl && k === Qt.Key_C) { if (event.modifiers & Qt.ShiftModifier) Quickshell.clipboardText = Core.reply; else if (say.input.selectedText) event.accepted = false; else if (a.marked?.selectedText) a.marked.copy(); else Core.stop() }
        else if ((k === Qt.Key_PageUp || k === Qt.Key_PageDown) && (a.wish || !a.shown)) body.go(k === Qt.Key_PageUp ? -1 : 1, a.wish && cmd.height > order.height ? order : body)
        else if (a.shown) event.accepted = false
        else if (ctrl && k === Qt.Key_N) a.renew()
        else if (ctrl && k === Qt.Key_D) a.details = !a.details
        else if (say.input.activeFocus && k === Qt.Key_Up) a.recall(-1)
        else if (say.input.activeFocus && k === Qt.Key_Down) a.recall(1)
        else event.accepted = false
    }

    component Words: Text { width: a.width; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
    component Press: Hit {   // a row that takes the keyboard
        x: -10; width: a.width + 20; activeFocusOnTab: true; chosen: activeFocus
        function once(event) { if (!event.isAutoRepeat) pressed() }
        Keys.onReturnPressed: event => once(event); Keys.onEnterPressed: event => once(event); Keys.onSpacePressed: event => once(event)
        onActiveFocusChanged: if (activeFocus) body.reveal(this)
    }
    component Mono: Rectangle {
        property alias text: words.text; property alias words: words
        width: a.width; height: words.height + 20; radius: Tokens.row; color: Tokens.raise
        TextEdit { id: words; x: 12; y: 10; width: parent.width - 24; readOnly: true; selectByMouse: true; activeFocusOnPress: false; persistentSelection: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; font { family: Tokens.mono; pixelSize: 13 }
            onSelectedTextChanged: if (selectedText) a.marked = words }
    }
    component Turn: Column {
        id: turn
        property string question; property string reply; property var steps: []; property string name; property string about; property bool past: false; property bool all: false
        width: a.width; spacing: 10
        Words { text: turn.question; visible: text; color: turn.past ? Tokens.soft : Tokens.ink; font.pixelSize: turn.past ? 15 : 21; maximumLineCount: 6; elide: Text.ElideRight }
        Column {
            width: parent.width; visible: turn.steps.length > 0 && (!turn.past || a.details)
            Press { visible: turn.steps.length > 5 && !turn.all; text: turn.steps.length - 5 + " earlier steps"; note: "Show"; onPressed: turn.all = true }
            Repeater {
                model: turn.steps.length
                Column {
                    id: st
                    required property int index
                    readonly property var s: turn.steps[index] ?? ({}); readonly property bool live: !turn.past && s.state === "running"
                    property bool own: false; readonly property bool open: own || a.details
                    readonly property string printed: live ? Core.out : open ? s.out : ""
                    width: turn.width; visible: turn.all || index >= turn.steps.length - 5
                    Press { text: st.s.what ?? ""; note: st.live && Core.asks.some(w => w.session === Core.chat) ? "waits for you" : st.s.state ?? ""; noteColor: note === "failed" ? Tokens.rose : st.live ? Tokens.ink : Tokens.soft; onPressed: st.own = !st.own; Accessible.description: "Shows the command" }
                    Mono { visible: st.open || st.printed; text: (st.open ? "$ " + st.s.command + (st.printed ? "\n" : "") : "") + st.printed.replace(/^\$ .*\n?/, ""); words.color: st.open ? Tokens.ink : Tokens.soft }
                }
            }
        }
        Markdown { id: md; width: parent.width; text: turn.reply; visible: text; look: one => Keeper.part(turn.name, one, turn.about, turn.question); onPicked: part => a.marked = part; onWent: a.done() }
        Column { width: parent.width; visible: a.details && !Core.busy
            Repeater { model: a.details && !Core.busy ? md.links : []; Press { required property string modelData; text: modelData; note: "Opens in Firefox"; onPressed: md.open(modelData) } } }
    }

    // a card in place of the conversation: the model, when none is chosen, or Wi-Fi
    Column {
        id: cardBox
        y: a.wish ? wishBox.height : 0; width: parent.width; spacing: 8; visible: a.shown
        Words { text: card.item?.title ?? ""; color: Tokens.ink; font.weight: 500 }
        Loader { id: card; width: parent.width; source: a.shown ? "cards/" + a.shown + ".qml" : ""; onLoaded: a.find() }
        Connections { target: card.item; function onDone() { a.back(); a.take() } }
    }

    Flickable {
        id: body
        property bool stay: true      // at the end, unless you scrolled away from it
        function go(d, what) { what.contentY = Math.max(0, Math.min(what.contentHeight - what.height, what.contentY + d * (what.height - 60))); stay = atYEnd }
        function reveal(item) { const y = item.mapToItem(col, 0, 0).y; if (y >= 0 && (y < contentY || y + item.height > contentY + height)) { contentY = Math.max(0, Math.min(contentHeight - height, y - 60)); stay = atYEnd } }
        x: -10; width: parent.width + 20; height: Math.max(0, Math.min(contentHeight, a.most - foot.height - (a.wish ? wishBox.height : 0), a.alone && a.wish?.id ? 0 : Keeper.middle && Core.question ? Math.min(col.height - now.y, a.most / 2) : contentHeight)); visible: !a.shown      // over a card in the middle no more than the present turn. What was before is there to scroll to
        contentHeight: col.height; clip: true; acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds; onMovementEnded: stay = atYEnd
        onContentHeightChanged: if (stay) contentY = Math.max(0, contentHeight - height)
        onHeightChanged: if (stay) contentY = Math.max(0, contentHeight - height)
        Column {
            id: col
            x: 10; width: a.width; spacing: 14; bottomPadding: Core.question ? 14 : 0
            Repeater { model: Core.past; Turn { required property var modelData; past: true; question: modelData.question; reply: modelData.reply; steps: modelData.steps; name: modelData.turn; about: modelData.about } }
            Turn { id: now; visible: Core.question; question: Core.question; reply: Core.reply; steps: Core.steps; name: Core.turn; about: Core.about }
            Press { visible: !a.busy && a.piece !== "" && a.piece === Core.about && a.state_ !== "growing"; text: a.undone === Core.turn ? "Put back as it was" : "Takes this change back"; note: a.undone === Core.turn ? "" : "Undo"; onPressed: if (a.undone !== Core.turn) { const t = Core.turn; Keeper.undo(a.piece, () => a.undone = t) } }
            Column {
                width: parent.width; visible: Core.files.length > 0
                Repeater { model: Core.files.slice(0, 6); Hit { required property var modelData; x: -10; width: a.width + 20; text: Core.plain(modelData.path); note: /^[A?]/i.test(modelData.status) ? "new" : /^D/i.test(modelData.status) ? "removed" : "changed" } }
                Item { width: parent.width; height: 41
                    Hex { id: undo; y: 8; visible: !Core.undone; enabled: !Core.busy; text: "Undo"; onPressed: Core.undo(); Accessible.description: "Puts these files back as they were" }
                    Words { x: undo.visible ? undo.width + 14 : 0; width: a.width - x; anchors.verticalCenter: undo.verticalCenter; text: Core.undone || (Core.files.length > 6 ? "and " + (Core.files.length - 6) + " more files. " : "") + "Puts the files back as they were" } }
            }
            Repeater { model: Core.waiting; Hit { required property string modelData; x: -10; width: a.width + 20; text: modelData; note: "Next" } }
            Column {
                id: trouble
                readonly property string words: Core.error || (Core.held ? !Core.up ? "Waiting for Astrid to start" : Core.offline ? "Not connected. Choose a Wi-Fi network, then this is sent" : "One moment" : Core.slow ? "No answer yet. " + (Core.offline ? "This computer is not connected" : (Core.provider?.name ?? "The provider") + " may be slow or out of reach") : Core.busy && !Core.up ? "The connection to Astrid was lost. Waiting for her" : Core.note)
                readonly property string help: Core.fix || (Core.offline && (Core.held || Core.slow) ? "wifi" : "")
                width: parent.width; spacing: 10; visible: words
                Words { text: trouble.words; color: Core.error ? Tokens.ink : Tokens.soft; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
                Row { spacing: 10; visible: trouble.help || Core.error || Core.slow
                    Hex { visible: trouble.help; text: trouble.help === "wifi" ? "Wi-Fi" : "Model"; onPressed: a.extra = trouble.help }
                    Hex { visible: Core.error; text: "Ask again"; onPressed: { const text = Core.question; Core.question = ""; a.ask(text) } }
                    Hex { visible: Core.slow; text: "Stop"; onPressed: Core.stop() } }
            }
        }
        Rectangle { visible: body.contentHeight > body.height; anchors.right: parent.right; y: body.contentY + body.visibleArea.yPosition * body.height; width: 2; height: body.visibleArea.heightRatio * body.height; color: Tokens.edge }
    }

    // what she may not do without you
    Column {
        id: wishBox
        y: a.shown ? 0 : foot.y - height
        width: parent.width; spacing: 10; topPadding: 4; bottomPadding: 14; visible: a.wish
        readonly property int secs: Math.max(0, Math.round(((a.wish?.until ?? 0) - Core.now) / 1000))
        Words { text: a.wish?.id ? a.wish.words : a.wish?.session === Core.chat ? "Astrid wants to run this command" : "Astrid wants to run this command for another task"; color: Tokens.ink; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
        Flickable {
            id: order
            visible: cmd.text !== ""; width: parent.width; height: Math.min(cmd.height, 180); contentHeight: cmd.height; clip: true; acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds
            Mono { id: cmd; text: a.wish?.command ?? a.wish?.lines.join("\n") ?? ""; words.wrapMode: a.wish?.command === undefined ? TextEdit.Wrap : TextEdit.WrapAnywhere; words.Accessible.role: Accessible.StaticText; words.Accessible.name: text }
        }
        Words { visible: cmd.height > 180; text: "Longer than what you see: " + cmd.words.lineCount + " lines. Page Down shows the rest"; color: Tokens.gold }
        Entry { id: place; visible: !!a.wish?.needs; width: parent.width; hint: "Town and state, such as Austin, Texas"; onDone: if (a.armed) a.allow(true) }
        Words { visible: !!a.wish?.command && a.wish.what !== a.wish.command; text: "She says: " + (a.wish?.what ?? ""); maximumLineCount: 2; elide: Text.ElideRight }   // her words must not push the command out of sight
        Words { visible: !!a.wish?.hard; text: "This is hard to undo"; color: Tokens.rose }
        Words { visible: !!a.wish?.why; text: a.wish?.why ?? "" }
        Row {
            spacing: 10
            Hex { text: "Allow"; enabled: a.armed; onPressed: a.allow(true) }
            Hex { visible: !!a.wish?.always; text: "Always"; enabled: a.armed; onPressed: a.allow(true, true) }
            Hex { text: "Do not allow"; onPressed: a.allow(false) }
            Words { width: implicitWidth; height: 33; verticalAlignment: Text.AlignVCenter; font.pixelSize: 13; text: "Ctrl+Enter allows, Esc does not. No answer in " + Math.floor(wishBox.secs / 60) + ":" + String(wishBox.secs % 60).padStart(2, "0") + " means no" }
        }
    }

    Column {
        id: foot
        anchors.bottom: parent.bottom; width: parent.width; visible: !a.shown
        Item {
            width: parent.width; height: 38
            Entry { id: say; focus: true; width: parent.width - side.width - 14; hint: a.busy ? "Add something" : Core.question ? "Say more" : "Ask Astrid"; onDone: a.send() }
            Hex { id: side; anchors.right: parent.right; text: a.busy || Core.held ? "Stop" : "New"; onPressed: if (a.busy || Core.held) Core.stop(); else if (!calm.running) a.renew(); Accessible.description: a.busy ? "Stops Astrid" : "Starts a new subject" }
        }
        Words { height: 24; verticalAlignment: Text.AlignBottom; font.pixelSize: 13; elide: Text.ElideRight; wrapMode: Text.NoWrap
            visible: text; text: a.wish?.id || a.QsWindow.window?.keyless ? "" : a.wish ? a.doing : twice.running && a.busy ? "Press Esc again to stop her" : a.busy ? Core.doing + (a.near ? "    Enter brings it here" : "") + "    Esc twice stops    Ctrl+D details"
                : a.near ? a.state_ !== "unfinished" && Keeper.place(a.piece) === "In the middle" ? "Enter or Esc goes back to it" : (a.state_ === "unfinished" ? "Not finished. Enter goes on" : "Enter brings it here") + "    Esc goes on working" : "Ctrl+N new subject    Up last question    Ctrl+D details    Ctrl+Shift+C copy the answer" }
    }
}
