import QtQuick
import Quickshell
import Quickshell.Wayland
import QtQuick.Effects
import "hits.js" as H

// The open Line: what you type on top, what it can do below, the facts last. The bottom edge stays, the top moves
FocusScope {
    id: l
    property bool open: false; property string screen: Quickshell.screens[0]?.name ?? ""
    property string card: ""; property bool answering: false; property bool news: false      // Astrid has answered and nobody saw it
    property bool alone: false        // a question opened it, not the person
    property bool offered: false      // this question has opened it once
    property string told: ""; property string acting: ""; property bool halted: false
    property string opening: ""       // the program that was just chosen, until its window is there
    property string naming: ""        // while a name is typed below a Flare: what the keys do, or that another one has it
    property string went: ""          // the last sentence that has to be seen, such as how a change to the system went
    property string reading: ""       // what Astrid reads of others: before everything else that is said, so that nobody misses it
    property var at: null             // where the pointer was last
    property bool keyless: false      // hands free opened it: the keys stay where they were until Super+Space, or an Enter that was meant for a letter would be one for "Shut down"
    property bool spoken: false       // hands free chose the row that waits for a yes, and an Enter on its way is none: it was meant for what stood there before. Super+Space first, there too
    property alias voice: ears; property alias typed: input.text
    readonly property var astrid: answer.item
    readonly property bool busy: astrid?.busy ?? false; readonly property bool wants: astrid?.pending ?? false
    readonly property bool asks: rootd.asking || polkit.asking
    readonly property string view: asks ? "asks" : card ? "card" : answering ? "answer" : "hits"
    readonly property Item body: rootd.asking ? rootd : polkit.asking ? polkit : view === "card" ? deck : view === "answer" ? answer : rows

    // The closed Line
    readonly property string work: rootd.working ? rootd.working.title + ": working" : ""
    readonly property real level: rootd.held > 0 ? rootd.held : Facts.level
    // While Astrid has a window the engine says so: these words come and go with the gold frame. What desk says itself is only for a moment. The engine's own key works also while this shell hangs
    readonly property int held: Niri.field?.held ?? 0; onHeldChanged: if (!held) acting = ""
    readonly property string hers: held ? "Astrid is working in " + H.brief(Niri.nameOf(Niri.windows.find(w => w.id === held)), 24) : acting
    readonly property bool lit: asks || hers !== "" || rootd.working !== null || busy || wants || ears.free || Facts.asker !== null
    // Who is in here, that nobody gets in, and who asks to be let in, for as long as it is so. A question comes before it, whole: that is what Super+Y allows. Who asks waits for what happened while nobody was here: that may be about this very device, and both do not always fit
    readonly property string here: [Facts.visit, Facts.nobody && told !== Facts.nobody ? "Nobody gets in" : "", Facts.asker && !rootd.asking && !told.startsWith("While you were away: ") ? Facts.asker.name + " asks to be let in" : ""].filter(Boolean).join(". ")
    readonly property string seen: asks || wants ? Facts.used : Facts.live
    readonly property string calls: rootd.asking ? rootd.letter ? "Super+Y to send this letter" : "Super+Y to allow: " + rootd.title : polkit.asking ? "Your password is needed" : wants ? astrid.doing : ""
    readonly property string rests: (hers && hers + (Niri.field ? ". Hold Esc to stop" : ". Super+Esc stops")) || opening || (Niri.field?.distance === 2 && (ears.escapes ? "The world" : "The world. Esc goes back")) || work || (astrid?.doing ?? "")
    property bool guided: false      // the tour says it already
    readonly property string tip: Niri.elsewhere || (!guided && Niri.at && !Niri.windows.length && found.used.length < 4 ? "Super+Space opens and finds anything" : "")
    // All of it in one sentence, for a screen reader and for `line state`: what is most important comes first, and hides what is less
    readonly property string say: [ears.tells, seen, asks || wants ? "" : here, calls || (Facts.level >= 0 ? Facts.shown : reading || naming || told || way || (Niri.field?.stopped && "Astrid is stopped") || Notes.fresh || rests || (news ? "Astrid has answered" : "") || (messages ? messages + (messages > 1 ? " messages" : " message") : "") || tip), asks || wants ? here : ""].filter(Boolean).join(". ")
    // For the eyes it is two things. What goes on stands in the island for as long as it does: who listens or watches first
    readonly property string goes: [seen, here, ears.tells, calls || naming || rests || (Niri.field?.stopped && "Astrid is stopped")].filter(Boolean).join(". ")
    // What came is a card below it: {key, text, note: what a press does, act, shut: what puts it away, more: [[word, act]], calls: it waits for you, must: also over a fullscreen program}. The open Line says the first ones itself
    readonly property var cards: {
        const l = [], row = told && told === News.words && News.now.length === 1 ? stands.find(x => x.text === told) : null
        if (!open) {
            if (calls) l.push({ key: "calls " + calls, text: calls, note: rootd.asking ? "Shows what it is" : "Opens it", act: () => show("", screen), calls: true, must: true })
            if (reading) l.push({ key: "reading", text: reading, must: true, shut: () => reading = "" })
            if (told && told !== News.words) l.push({ key: "told " + told, text: told, must: told === went, shut: () => told = "" })
            if (way) l.push({ key: "way", text: way, note: "Brings it back", act: () => Niri.act("Field", { what: "undelete-flare" }) })
            if (news) l.push({ key: "answer", text: "Astrid has answered", note: "Shows it", act: () => { show("", screen); answering = true }, shut: () => news = false })
            if (tip) l.push({ key: "tip " + tip, text: tip })
        }
        if (told && told === News.words) l.push(Object.assign({ key: "news " + told, text: told }, row, { shut: () => told = "" }))
        if (Notes.newest) l.push(Object.assign(noted(Notes.newest), { shut: () => Notes.fresh = "" }))
        return l.filter(c => !put.includes(c.key))
    }
    property var put: []; function puts(c) { if (c.shut) c.shut(); else put = put.concat(c.key).slice(-20) }       // put away, though it is still so
    // What nobody has answered or put away yet: the island has the number, and a row for each when it is open
    function noted(x) { return { key: "note " + x.id, text: Notes.said(x), note: Notes.does(x), act: () => Notes.act(x), shut: () => x.dismiss(), more: x.actions.filter(a => a !== Notes.main(x) && a.text).slice(0, 2).map(a => [H.flat(a.text).slice(0, 24), () => a.invoke()]) } }
    readonly property var stands: [...News.list.map(x => ({ key: x.key, text: x.name, note: x.hit.no ? "It is yours" : x.note, act: () => { if (x.until !== Infinity) News.forget(x); found.finds.go(x.hit) }, shut: () => News.forget(x), more: x.hit.no ? [["Not yours", () => found.finds.go(x.hit.no)]] : [] })),
        ...Notes.list.map(noted).reverse(), ...Keeper.notes.filter(x => /^note:(says|draw)/.test(x.key)).map(x => ({ key: x.key, text: x.name, note: x.note, act: x.act, shut: x.shut }))]
    // Nobody is asked before a Flare is deleted, so its way back is said for as long as its programs live on. What a timer says in between passes, and this stands there again
    readonly property string way: Niri.field?.flares.some(x => x.deleted) ? "Deleted. Super+Shift+N brings it back" : ""
    onWayChanged: if (way) { told = ""; put = put.filter(k => k !== "way") }      // what somebody has just done comes before what was said until then

    readonly property int messages: Notes.list.length + Keeper.unread

    // The open one says this in its last row, in place of the network
    readonly property string heard: [ears.tells, reading || (Keeper.carries(input.text) ? (Keeper.carried.name ? `"${Keeper.carried.name}"` : "What the card shows") + " goes along" : "") || (told === News.words && !input.text ? "" : told) || way || work || found.finds.missed || (wants && view !== "answer" ? astrid.doing : ""), keyless && !ears.free && !busy && !wants && !Core.held ? "Super+Space, then Esc closes it" : ""].filter(Boolean).join(". ")

    // With nothing typed, or once the person moved, what is chosen stays chosen while the list changes. Otherwise the best is, and what comes later by itself (a mail, a window, a song) does not take its place: only what was looked for because of these words
    readonly property var hits: found.list
    property int chosen: 0; property string kept: ""; property string stood: ""; property string sure: ""; onSureChanged: if (!sure) spoken = false      // stood: the row that is chosen now
    onKeptChanged: found.mark.kept = kept
    onHitsChanged: {
        const best = Math.max(0, hits.findIndex(h => h.first)), stays = kept || (input.text && !soon.running && !/^((file|look|state|at:world):|door:https)/.test(hits[best]?.key) && !(Core.none && stood === "ask" && !(found.finds.shop(hits[best] ?? {}) && !called(hits[best]))) ? stood : "")
        let i = soon.running && !input.text ? 0 : stays ? hits.findIndex(h => h.key === stays) : best
        if (i < 0) i = kept ? Math.max(0, Math.min(chosen, hits.length - 1)) : best
        chosen = i; stood = hits[i]?.key ?? ""; if (kept || !input.text) kept = stood
        if (waits.running && /^at:world:/.test(stood)) { waits.stop(); Qt.callLater(act, chosen, waits.alone, true) }
    }
    // "Where is my phone?" is answered here, a moment later than Enter can come. Only what nobody here knows goes on to Astrid
    Timer { id: waits; property bool alone; interval: 400; onTriggered: if (l.open) l.act(l.chosen, alone, true) }
    // Without a model a program to install stands in the chosen place only when it is called what was typed: "stop" is not Stoplight Studio
    function called(h) { const q = H.fold(input.text.trim()); return H.score(q, [H.fold(h.name.slice(8))]) >= 94 || h.at.split(/[.:]/).pop().toLowerCase() === q }
    Timer { id: soon; interval: 150 }      // since it opened, or since the last key: before anybody can have read a row, the first one is chosen also when the words of a sheet come only now
    function choose(i) { soon.stop(); chosen = i; stood = kept = hits[i].key; if (sure !== kept) sure = ""; const y = i * 38.5; flick.contentY = Math.max(y + 38.5 - flick.height, Math.min(y, flick.contentY)) }
    function act(i, alone, late) {
        const h = hits[i]
        if (!h) return
        if (h.key === "ask" && !late && !kept && !found.finds.over && /^where\b/i.test(input.text)) { waits.alone = !!alone; found.finds.look(); return waits.start() }
        if ((h.sure || alone && ears.ends(h)) && sure !== h.key) { sure = h.key; choose(i); early.restart() }
        if (sure === h.key && early.running) return
        found.use(h.key); h.act(); if (!h.stay) close()
    }

    function show(text, name) { screen = name || Niri.output || Quickshell.screens[0]?.name || ""; input.text = text || ""; card = ""; at = null; alone = keyless = false; answering = wants && !text; open = true; soon.restart(); place() }
    function close() { open = false; alone = keyless = false; card = ""; input.text = ""; sure = kept = ""; answering = false }
    function toggle() { if (!open) show(); else if (keyless || spoken) { keyless = spoken = false; place() } else if (ears.held || ears.ear) ears.late = true; else less() }
    // Over an answer or a card the key means the next thing to ask for: first the empty Line, then away
    function less() { if (/^(card|answer)$/.test(view)) { card = input.text = ""; answering = alone = false; place() } else close() }
    function ask(text) { if (!astrid) return tell("Astrid is not installed"); if (!open) show(); card = ""; input.text = ""; answering = true; astrid.ask(text) }
    function stop() { if (ears.free) ears.turn(); else if (ears.ear) return ears.drop(); halted = busy; astrid?.stop() }
    function openCard(name) { if (!Object.keys(found.cards).includes(name)) return false; if (!open) show(); input.text = ""; card = name; return true }
    function write(text) { input.text = text }
    // A thing of a sheet goes along with what is asked: the obvious request stands there to be sent, or to be typed over
    function about(o) { if (open) close(); Keeper.carried = { words: H.flat(o.words).slice(0, 300), data: o.text, name: H.flat(o.name).replace(/["“”„]/g, "'").slice(0, 60) || "The sheet" }; show(Keeper.carried.words); input.selectAll() }
    function sheet(at, name) { found.finds.sheet(at, name) }
    function reads(what) { reading = "Astrid reads " + H.flat(what).slice(0, 120); reader.restart() }
    Timer { id: reader; interval: 6000; onTriggered: if (l.near) restart(); else l.reading = "" }
    function tell(text) { told = text; six.restart() }
    // For what has to be seen, also over a fullscreen program
    function must(text) { went = text; tell(text) }
    function does(text) { acting = text; three.restart() }
    function report() {
        const exact = /^The exact place/.test(Keeper.carried?.data)      // it goes to Astrid with Enter, and to no program before that
        return { open: open, view: view, text: exact ? "" : input.text || (view === "answer" && astrid?.typed || ""), hits: hits.map((h, i) => exact ? ["World", h.key === "ask" ? h.note : ""] : /^world:/.test(h.at) ? ["World", ""] : [h.name, noteOf(h)]), card: card, busy: busy, mode: Core.mode, pending: asks || wants, notes: Notes.list.length, chosen: chosen, goes: goes, cards: cards.map(c => c.text), kept: stands.length, say: exact ? "The exact place goes along" : open && heard || say }
    }
    function noteOf(h) { return h.key === sure ? keyless || spoken ? "Super+Space, then Enter" : "Press Enter again" : h.note }
    Connections {
        target: Keeper
        function onSaid(text, must) { if (must) l.must(text); else l.tell(text) }
        function onWrites(text) { l.show(text) }
        function onPressed() { l.pressed() }
    }
    // That everybody was put out comes even before what Astrid reads, and it is not said any more once they may come in again
    Connections { target: Facts; function onTells(text) { if (text === Facts.nobody) l.reading = ""; l.must(text) } function onNobodyChanged() { if (!Facts.nobody && l.told.startsWith("Everybody is out")) l.told = "" } }
    Connections { target: News; function onPressed() { l.pressed() } function onTaken(words) { if (l.told === words) l.told = "" } }
    function pressed() { if (!open) offer() }      // who just pressed a button waits for this question and types nowhere
    // The keyboard goes to what can use it
    function place() { flick.contentY = 0; if (!open) return; if (rootd.asking) rootd.forceActiveFocus(); else if (polkit.asking) polkit.take(); else if (card) deck.item?.take(); else if (answering) astrid.take(); else input.forceActiveFocus() }
    onBodyChanged: Qt.callLater(place)
    // A question comes: as if the Line had not been open
    onAsksChanged: if (asks) asked()
    function asked() { if (!keyless) return; if (free) { keyless = false; place() } else close() }
    onBusyChanged: if (!busy) { if (held) Niri.act("Field", { what: "let-go" }); if (view !== "answer" && !halted) news = true; halted = false }
    onViewChanged: if (view === "answer") news = false
    onWantsChanged: if (wants) { asked(); if (!open) { if (free) offer() } else if (view === "hits" && !input.text && !ears.ear) answering = true }

    function key(e) {
        if (e.modifiers & Qt.MetaModifier && e.text >= " ") { e.accepted = true; return }      // Super is for the desktop: a letter with it writes nothing
        if (ears.free && e.key === Qt.Key_Escape) { e.accepted = true; return ears.turn() }
        if (!open || view === "answer") return
        if (ears.ear) { e.accepted = true; if (e.key === Qt.Key_Escape) ears.drop(); return }
        const list = view === "hits", n = hits.length, enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter, shut = e.key === Qt.Key_W && e.modifiers & Qt.ControlModifier || e.key === Qt.Key_Delete && !input.text && /^note:/.test(hits[chosen]?.key ?? "")
        if (e.isAutoRepeat && (e.key === Qt.Key_Escape || enter || shut)) e.accepted = true
        else if (e.key === Qt.Key_Escape) { e.accepted = true; if (rootd.asking) rootd.refuse(); else if (polkit.asking) polkit.refuse(); else if (list && input.text) input.text = ""; else close() }
        else if (list && enter) { e.accepted = true; if (!spoken || hits[chosen]?.key !== sure) act(chosen) }
        else if (list && e.key === Qt.Key_Delete && e.modifiers & Qt.ControlModifier && hits[chosen]?.toss) { e.accepted = true; if (!e.isAutoRepeat) hits[chosen].toss() }     // a piece is thrown away
        else if (list && e.key === Qt.Key_Right && !input.text && hits[chosen]?.right) { e.accepted = true; hits[chosen].right() }      // the next song
        else if (list && shut && hits[chosen]?.shut) { e.accepted = true; hits[chosen].shut() }
        else if (list && e.key === Qt.Key_Tab && input.text && n) { e.accepted = true; input.text = hits[chosen].name.replace(/^= /, "") }
        else if (e.key === Qt.Key_Up || e.key === Qt.Key_Down) { e.accepted = true; const d = e.key === Qt.Key_Up ? -1 : 1; if (!list) scroll(d * 60); else if (n) { input.forceActiveFocus(); choose((chosen + d + n) % n) } }
        else if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) { e.accepted = true; scroll((e.key === Qt.Key_PageUp ? -1 : 1) * flick.height * 0.9) }
        else if (list && !input.activeFocus && /^[^\x00-\x20\x7f]/.test(e.text)) { e.accepted = true; input.forceActiveFocus(); input.insert(input.length, e.text) }     // after Tab went to the facts
    }
    function scroll(d) { flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + d)) }

    Binding { target: Facts; property: "open"; value: l.open }
    property bool near: false      // the pointer is on a card: nobody takes away what somebody reads
    Timer { id: six; interval: 6000; onTriggered: if (l.near) restart(); else l.told = "" }
    Timer { id: three; interval: 3000; onTriggered: l.acting = "" }
    Timer { id: eight; interval: 8000; onTriggered: l.opening = "" }
    // A program that does not hand on what the engine gave it at its start would rest. But it was asked for, so it is called from here, if the hands lay still since then: who types goes on where they are
    IdleMonitor { id: hands; property bool moved: false; enabled: eight.running || call.running; timeout: 0.2; respectInhibitors: false; onEnabledChanged: moved = false; onIsIdleChanged: if (!isIdle) moved = true }
    Timer { id: call; property int id; interval: 450; onTriggered: if (hands.isIdle && !hands.moved && !Niri.at?.middle.includes(id)) Niri.act("FocusWindow", { id: id }) }
    function came(id) { opening = ""; if (eight.running) { call.id = id; call.restart(); eight.stop() } }
    // A program with one window for all its files puts this one there too, wherever that stands
    property var wanted; function took() { const w = eight.running && Niri.windows.find(w => wanted.others.includes(w.id) && w.title?.includes(wanted.name)); if (w) came(w.id) }
    // Or it needs no new window: another one comes to the front, or the one there has a new title
    readonly property string front: Niri.focused === null ? "" : Niri.focused + " " + Niri.windows.find(w => w.id === Niri.focused)?.title; property string was: ""
    onFrontChanged: if (front) { if (front !== was) opening = ""; was = front }
    Connections { target: Niri; function onOpened(id) { if (!Niri.awaited(id)) l.came(id) } function onWindowsChanged() { l.took() } function onPhotographed(pid) { Facts.photo(pid, l.hers !== "") } }
    Timer { id: early; interval: 500 }      // the second half of a double click is no second yes

    // A question may open the Line when it comes, but not while the person types somewhere else: then the closed Line says it, and what is typed goes where it should.
    // Only for a password it also waits for a pause, as it mostly follows from what the person just did
    IdleMonitor { id: still; timeout: 2; respectInhibitors: false }
    readonly property bool free: still.isIdle || Niri.focused === null && !naming
    readonly property bool due: polkit.asking && !open && free
    function offer() { show(); alone = true }
    onDueChanged: Qt.callLater(() => { if (l.due && !l.offered) { l.offered = true; l.offer() } })
    readonly property bool needed: asks || wants
    onNeededChanged: if (needed) gone.stop(); else { offered = false; if (alone) astrid?.tried ? gone.restart() : close() }
    Timer { id: gone; interval: 150; onTriggered: if (l.alone) l.close() }      // a town that was not found is asked for again at once
    // What was said before does not stand under a new question, or a letter would look as if it had gone already
    Connections { target: rootd; function onAskingChanged() { found.finds.going = ""; if (!rootd.asking) return; l.told = ""; if (!l.open && (l.free || rootd.pending.title === rootd.send && found.finds.front?.app_id === "astrid-sheet")) l.offer() } function onSaid(text) { found.finds.going = ""; if (Keeper.locked()) Keeper.unheard = text; l.must(text) } function onDid(title) { if (title === "Open a page for your own devices") { if (!input.text) l.close(); l.sheet("world:page", "The address") } } }

    visible: open
    width: Math.min(760, (parent?.width ?? 760) - 48); height: 78.5 + head + flick.height
    readonly property real head: view === "answer" ? 0 : 43.5; readonly property real room: Math.floor((parent?.height ?? 1000) * 0.7 - 78.5 - head)      // Astrid's answer has the question and a line of its own
    x: ((parent?.width ?? 0) - width) / 2; y: (parent?.height ?? 0) - 22 - height
    Keys.onPressed: e => key(e)
    Accessible.role: Accessible.Dialog; Accessible.name: "The Line"

    Hits {
        id: found
        open: l.open && l.view === "hits"; history: rootd.history; missing: rootd.missing; asked: l.astrid?.question ?? ""; doing: l.astrid?.doing ?? ""; news: l.news
        onAsk: text => l.ask(text); onCard: name => l.openCard(name); onBack: name => rootd.propose("goback", { name: name }); onAnswer: l.answering = true; onWrite: text => l.write(text); onFinished: l.close(); onRoot: (action, args) => { l.alone = true; rootd.propose(action, args) } onWantStates: rootd.look(); onOpens: name => { if (!name) { l.opening = ""; return } l.told = rootd.missing = ""; l.opening = "Opening " + name; l.wanted = { name: name, others: Niri.windows.filter(w => !w.title?.includes(name)).map(w => w.id) }; eight.restart() }
    }

    RectangularShadow { anchors.fill: parent; radius: Tokens.panel; blur: 44; offset.y: 14; color: Tokens.shadow }
    Rectangle { anchors.fill: parent; radius: Tokens.panel; color: Tokens.line; border { width: 1; color: Tokens.edge } MouseArea { anchors.fill: parent } }
    Item {
        visible: l.head > 0; x: 23; y: 21; width: l.width - 46; height: 31.5
        TextInput {
            id: input
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
            visible: l.view === "hits"; opacity: ears.ear ? 0 : 1; focus: true; clip: true; selectByMouse: true; maximumLength: 4000
            color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; font { family: Tokens.mono; pixelSize: 18 }
            cursorDelegate: Rectangle { width: 1; color: Tokens.ink; visible: input.activeFocus && !l.keyless }     // Qt's own blinks, and draws a frame each time, also while the Line is closed
            onTextChanged: { waits.stop(); l.kept = ""; l.sure = ""; soon.restart(); found.text = text; flick.contentY = 0 }
            Keys.onPressed: e => l.key(e)
            Accessible.role: Accessible.EditableText; Accessible.name: hint.text
            Text { id: hint; visible: !input.text; text: "Open, find, do or make anything"; color: Tokens.faint; font: input.font }
        }
        Text { visible: !input.visible; anchors.verticalCenter: parent.verticalCenter; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: rootd.asking ? rootd.title : polkit.asking ? "Password needed" : deck.item?.title ?? ""; color: Tokens.ink; font: input.font }
    }
    Ears { id: ears; x: 23; y: 21; width: l.width - 46; height: 31.5; line: l; known: found }
    Flickable {
        id: flick
        x: 13; y: 19 + l.head; width: l.width - 26; height: Math.min(contentHeight, l.room); contentHeight: l.body.height
        clip: contentHeight > height; interactive: contentHeight > height; boundsBehavior: Flickable.StopAtBounds
        Column {
            id: rows
            width: flick.width; visible: l.view === "hits"
            Repeater {
                model: Math.max(found.most + Notes.most, l.hits.length)
                Hit { required property int index; readonly property var h: l.hits[index] ?? null; visible: h !== null; width: rows.width; text: h?.name ?? ""; note: h ? l.noteOf(h) : ""; chosen: l.chosen === index; onPressed: l.act(index) }
            }
        }
        // The hand chooses, not a row that appears or moves under a resting pointer
        MouseArea {
            anchors.fill: rows; visible: rows.visible; acceptedButtons: Qt.NoButton; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            onPositionChanged: e => { const p = mapToItem(null, e.x, e.y), i = Math.floor(e.y / 38.5); if (l.at && Math.hypot(p.x - l.at.x, p.y - l.at.y) < 1) return; if (l.at && i < l.hits.length && i !== l.chosen) l.choose(i); l.at = p }
        }
        // What is not seen is not enabled, so that it can not take the keyboard from a question
        Loader { id: answer; x: 10; width: rows.width - 20; visible: l.view === "answer"; enabled: visible; source: "Answer.qml"; Binding { target: answer.item; property: "most"; value: l.room } Binding { target: answer.item; property: "alone"; value: l.alone } }
        Loader { id: deck; x: 10; width: rows.width - 20; visible: l.view === "card"; enabled: visible; source: l.card ? "cards/" + l.card + ".qml" : ""; onLoaded: Qt.callLater(l.place); onStatusChanged: if (status === Loader.Error) Qt.callLater(() => { l.tell("This does not open"); l.close() }) }
        Rootd { id: rootd; x: 10; width: rows.width - 20; visible: asking }
        Polkit { id: polkit; x: 10; width: rows.width - 20; visible: asking && !rootd.asking; enabled: visible }
    }
    Rectangle { visible: flick.contentHeight > flick.height + 1; x: l.width - 6; y: flick.y + flick.visibleArea.yPosition * flick.height; width: 3; radius: 1.5; height: flick.visibleArea.heightRatio * flick.height; color: Tokens.edge }
    Connections { target: deck.item; function onDone() { l.close() } }
    Connections { target: answer.item; function onDone() { l.close() } }

    component Fact: Text {
        id: fact
        property string card: ""; readonly property bool hot: card !== "" && (over.containsMouse || activeFocus)
        visible: text !== ""; height: 19.5; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText; color: hot ? Tokens.ink : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 }
        activeFocusOnTab: card !== ""; Keys.onReturnPressed: l.openCard(card); Keys.onEnterPressed: l.openCard(card); Keys.onSpacePressed: l.openCard(card)
        Accessible.role: card ? Accessible.Button : Accessible.StaticText; Accessible.name: text; Accessible.onPressAction: l.openCard(card)
        MouseArea { id: over; anchors.fill: parent; enabled: fact.card !== ""; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: l.openCard(fact.card) }
    }
    Item {
        x: 23; y: l.height - 59.5; width: l.width - 46; height: 40.5
        Rectangle { y: 10; width: parent.width; height: 1; color: Tokens.edge }
        Rectangle { y: 9; width: parent.width * Math.max(0, l.level); height: 3; radius: 1.5; color: Tokens.gold }
        Row {
            id: facts
            y: 21; readonly property var shown: [one, two, three_, four].filter(t => t.visible)
            spacing: shown.length > 1 ? (parent.width - shown.reduce((s, t) => s + t.width, 0)) / (shown.length - 1) : 0
            Fact { id: one; text: rootd.asking ? rootd.other ? "Hold Super+Y on this computer's own keyboard, or on one with a cable" : "Hold Super+Y to " + rootd.to : polkit.asking ? "Enter continues" : l.open ? Facts.time : "" }
            Fact { id: two; text: [l.asks ? Facts.used : Facts.live, Facts.visit, l.heard].filter(Boolean).join(". "); color: Tokens.ink; width: Math.min(implicitWidth, l.width - 100 - one.width - three_.width - four.width); elide: Text.ElideRight }
            Fact { id: three_; text: l.asks ? "Esc refuses" : l.open && !l.heard ? Facts.network : ""; card: l.asks ? "" : "wifi" }
            Fact { id: four; text: rootd.asking ? rootd.seconds + (rootd.seconds === 1 ? " second left" : " seconds left") : l.asks ? "" : l.open ? Facts.battery : ""; card: l.asks ? "" : "power" }
        }
    }
}
