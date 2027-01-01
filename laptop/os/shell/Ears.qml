import QtQuick
import Quickshell
import Quickshell.Io

// Super+Space held down: what is said stands in the Line, letting go sends it. One process of bin/ears for each time, so while nobody speaks nothing is there.
// It lies over the Line's own field and draws the words: what two passes of Whisper agree on is white, the rest faint
// Hands free, Super+Shift+Space: one process goes on listening and says itself where a sentence ends. Then the words go the same way. But no key was touched, so nothing that waits for a yes gets one here
Item {
    id: e
    required property var line; required property var known      // the Line, and what it can find: the programs, and what was used lately
    property var ear: null                        // the process that listens, or that still finds the last words. The one for hands free only while it hears something for Astrid
    readonly property bool held: Niri.field?.talk ?? false
    property bool on: false; property bool chat: false      // it hears now; and what it hears goes on with the conversation that was there
    property bool late: false                     // the Line was open at the press: a short one closes it, a long one listens
    property string front: ""                     // said just before. Who presses again while the last words are being found goes on speaking
    property string text: ""; property int sure: 0
    readonly property bool off: !line.open || line.asks      // no word answers a question, and nobody listens behind a closed Line
    readonly property string hint: ear ? on ? "Listening" : "One moment" : ""

    onHeldChanged: if (held) { late = false; wait.restart() } else if (wait.running) { wait.stop(); if (front && !ear) send(front.trim()); else if (late && !ear) line.less(); late = false } else if (ear) ear.stop()
    onOffChanged: if (off) drop(line.asks)      // a question hides the words, it does not take them
    Timer { id: wait; interval: 300; onTriggered: { e.late = false; if (e.ear) restart(); else if (!e.line.asks && !Keeper.locked()) e.listen() } }

    function listen() { opens(); on = false; ear = one.createObject(e, { names: names() }); ear.running = true }
    function opens() {
        if (!front) chat = line.view === "answer" && !line.wants      // a question opened it so, not the person
        text = front; sure = front.length
        if (!line.open || line.view !== "hits") line.show()
        line.answering = false
    }
    function drop(keep) { if (!ear && !front) return; if (ear && ear === stays) over = true; else if (ear) ear.running = false; ear = null; on = false; front = text = ""; if (!keep) line.write("") }
    // The programs used last, then others. Not more: with a long list Whisper hears words in a fan and in breath, and with hardly any too
    function names() { return [...new Set(["Astrid", "Wi-Fi", "Bluetooth", ...known.used.map(k => known.apps.find(a => a.key === k)).filter(Boolean).concat(known.apps).map(a => a.name.replace(/[^\w .+-]/g, "").trim())])].filter(Boolean).slice(0, 15).join(", ") }
    function shows(words, n) { text = (front + words).slice(0, 4000); sure = front.length + n; line.write(text) }
    function last(who, m) {      // {"said":…} or {"no":…}
        if (who === stays) return ended(m)
        if (who !== ear) return
        const words = (front + (m.said ?? m.heard ?? "")).trim(); ear = null; on = false; front = text = ""; line.write(words)
        if (m.no && m.words && !(m.no === "silent" && words)) line.tell(m.words)
        if (m.said && held) front = words + " "      // the key is down again
        else if (m.said || m.no === "silent") send(words)      // what else came until something went wrong stays in the Line, to be put right by hand
    }
    // Nothing is done behind the lock, also when it came after the key went up: what was said stays in the Line. And "Shut down" is never the second yes, however often it is said
    // alone: hands free, so nobody touched a key for it, and it may have been said to somebody else in the room
    function send(words, alone) { front = ""; if (!words || Keeper.locked()) return; if (chat) line.ask(words); else Qt.callLater(() => { line.sure = ""; line.act(line.chosen, alone); line.spoken = !!alone && line.sure !== "" }) }
    // What of it waits for a key then, beside what always asks twice: whatever closes or throws away, sleep, and what is done to the things of a sheet
    function ends(h) { return /^(close|toss|word):|^do:(Sleep|delete)$/.test(h.key) && h.word !== "open" }

    // ---- hands free
    property bool free: false; property var stays: null; property bool hears: false      // it is on; the process that goes on listening; and its microphone is open
    property bool escapes: false      // Escape comes here, wherever the keyboard is
    property bool over: false; property real first: 0; property real quiet: 0      // the rest of this sentence is not for Astrid; when it was first heard of; since when the speakers are quiet
    property bool raised: false; property string wrote      // a voice opened the Line; and what it wrote there last
    // Her name comes first, or whatever is said in the room would be an order. After it 20 seconds need none, counted from her name and not from the last order: a film that goes on talking gets no further than that
    property bool near: false; Timer { id: named; interval: 20000 }      // this sentence began in these seconds
    // Whoever is at the Line by hand is not disturbed: neither what they type, nor a card that they opened. Half a password would go on into the chat
    readonly property bool there: line.open && !line.keyless; readonly property bool carded: there && (line.view === "card" || line.view === "answer" && line.astrid.shown !== "")
    readonly property bool writes: carded || line.naming !== "" || there && (line.view === "answer" ? line.astrid.typed !== "" : line.typed !== "" && line.typed !== wrote)
    // This stands in the Line, open or closed, for as long as it is on
    readonly property string tells: !free ? "" : (ear ? "Listening" : !hears ? "One moment" : writes ? carded ? "Waits while this is open" : "Waits while you type" : Facts.plays || !named.running ? 'Listening for "Astrid"' : "Listening") + (escapes ? ". Esc ends it" : ". Super+Shift+Space ends it")
    // Escape is for the program in front, but not while this is on: the engine reads other settings then, with one key more. Not in place of somebody's own ones, and not while a new engine may be on its way: the old one reads nothing any more after that, and would keep the key
    onFreeChanged: { escapes = false; own.reload(); if (!own.text() && !(free && line.work)) Niri.act("LoadConfigFile", { path: "/etc/niri/" + (free ? "free" : "config") + ".kdl" }) }
    FileView { id: own; path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/niri/config.kdl"; blockAllReads: true; printErrors: false }
    // Whoever holds Super+Space meanwhile is heard as always, and after that it goes on
    readonly property bool wanted: free && !held && (ear === null || ear === stays)
    onWantedChanged: { const p = stays; hears = over = false; first = 0; if (wanted) { stays = one.createObject(e, { names: names() }); stays.running = true } else if (p) { if (ear === p) drop(); stays = null; p.running = false } }
    readonly property bool asked: line.asks; onAskedChanged: if (asked) end()      // that needs the hands
    readonly property bool shut: !line.open; onShutChanged: if (shut) raised = false
    Connections { target: Niri; function onLoaded() { e.escapes = e.free } }
    Connections { target: Keeper; function onAloneChanged() { if (Keeper.alone) e.end() } }
    // Another microphone may stand where nobody thinks of it
    Connections { target: Facts; function onPlaysChanged() { if (!Facts.plays) e.quiet = Date.now() } function onMicChanged() { if (e.hears) e.end("The microphone changed") } function onMutedChanged() { if (Facts.muted) e.end("The microphone is muted") } }

    // The key, and Escape while it is on. Escape is given back in any case: a shell before this one may have left it so
    // What it says of a question that stands there is true as well: "Esc does not"
    function turn(off) { if (free) { if (off && there && line.view === "answer" && line.wants) line.astrid.allow(false); drop(); if (line.keyless) line.close(); end() } else if (off) freeChanged(); else if (!line.asks && !Keeper.locked()) { line.told = ""; free = true } }
    function end(why) {
        if (!free) return
        const waits = raised && line.view === "hits" && line.typed === wrote
        line.sure = ""; free = false; named.stop(); if (waits) line.close()      // "Shut down" does not go on waiting for its Enter when nobody is there any more
        if (!line.asks && !Keeper.locked()) line.must(["Hands free is off", why].filter(Boolean).join(". "))
    }
    function ended(m) {      // by itself. What was being said stays in the Line, to be sent by hand
        const words = ear === stays && (mine(m.heard ?? "")?.words || text)
        if (words) { ear = null; on = raised = false; text = ""; line.write(wrote = words) }
        end(m.words)
    }
    // What of it is for Astrid: from her name on. While the speakers play only the one sentence that begins with it: a film talks before it and goes on after it. Whisper writes her name in some ways
    function mine(all) {
        const flat = all.replace(/\b(mrs?|ms|dr|st|prof)\. /gi, "$1, ")      // no sentence ends there, and "Mrs. Astrid Berg" or "Astrid's brother" is somebody else
        const plays = Facts.plays || first - quiet < 3000, m = flat.match(/(?:^|[.!?] +)\W*(?:(?:hey|ok|okay),? )?[aeo]str[iu]de?\b(?!['’]s)[^\w$]*/i)
        if (!all || (plays || !near) && !m) return null
        const from = m && (plays || !near || !m.index) ? m.index + m[0].length : 0, to = plays ? from + flat.slice(from).split(/[.!?] +(?![a-z])/)[0].length : all.length; return { words: all.slice(from, to), from, to: to + 1, name: !!m }
    }
    function hear(m) {      // {"heard":…} while somebody speaks, {"said":…} when it is over
        const said = "said" in m, all = m.said ?? m.heard; if (!first) { first = Date.now(); near = named.running }
        const got = over || writes && (ear !== stays || line.view !== "hits") ? null : mine(all)
        if (got) {
            if (ear !== stays) { const fresh = !line.open, keyless = fresh || line.keyless; opens(); line.keyless = keyless; raised = raised || fresh; ear = stays; on = true; if (line.told !== line.went) line.told = "" }
            stays.stay(); shows(got.words, Math.max(0, (said ? all.length : m.sure) - got.from)); wrote = text
            if (said || got.to < m.sure) { over = true; if (got.name) named.restart(); take(got.words) }
        } else if (ear === stays) forget()
        if (said) { over = false; first = 0 }
    }
    function forget() { ear = null; on = false; text = ""; if (raised && line.view === "hits") line.close(); else line.write(wrote = "") }
    function take(words) {
        if (!words) { forget(); return Facts.plays && line.tell('Say it in one go, such as "Astrid, open Firefox"') }
        ear = null; on = false; text = ""; if (!yes(words)) return send(words, true)
        const asks = line.wants; if (asks) { line.write(wrote = ""); line.answering = true }      // her question stands there again, not the word
        line.tell("A yes needs a key: " + (line.keyless ? "Super+Space, then " : "") + (asks ? "Ctrl+Enter" : "Enter"))
    }
    // What Astrid only asks in her answer is answered by hand too. So a plain yes, alone or in front of more, is not sent by itself. There are more ways to say it than stand here: nothing that needs a yes may rest on this
    function yes(words) { return /^\W*(?:(?:oh|well|um+|uh|so|and|then|please|just|sure|ok|okay|alright|all right|fine|of course)\b\W*)*(?:(?:yes|yeah|yep|yup|go ahead)\b|(?:(?:sure|ok|okay|alright|all right|right|correct|exactly|(?:i )?agreed?|allow|allowed|approved?|accept|(?:i )?confirm(?:ed)?|proceed|go on|go for it|of course|absolutely|definitely|fine|sounds good|that['’]?s (?:fine|right|good)|please do|let['’]?s do it|(?:do|allow|send|delete|remove|buy|pay|order|accept|confirm|approve|take) (?:it|this|that|so|them))(?: (?:please|now|then))*\W*)$)/i.test(words) }

    Component {
        id: one
        Process {
            id: p
            property string names; property bool up: false; property bool over: false      // the key is up; the last line came
            function stop() { up = true; if (running) write('{"do":"stop"}\n') }
            function stay() { write('{"do":"stay"}\n') }      // a minute more
            command: ["/usr/lib/astrid/ears", names]; stdinEnabled: true
            stdout: SplitParser { onRead: l => { const m = JSON.parse(l), free = p === e.stays; if (m.on) { if (free) { e.hears = true; p.stay() } else if (p === e.ear) e.on = true } else if (free && !m.no) e.hear(m); else if ("heard" in m && !m.no) { if (p === e.ear) e.shows(m.heard, m.sure) } else { p.over = true; e.last(p, m) } } }
            onStarted: if (up) stop()
            onExited: { if (!over && (p === e.ear || p === e.stays)) e.last(p, { no: "failed", words: "Speech does not work right now", heard: p === e.stays ? "" : e.text.slice(e.front.length) }); destroy() }
        }
    }

    clip: true; visible: ear !== null
    Row {
        id: words
        x: Math.min(0, e.width - width); anchors.verticalCenter: parent.verticalCenter      // of what is long the end is seen
        Text { textFormat: Text.PlainText; text: e.text.slice(0, e.sure); color: Tokens.ink; font { family: Tokens.face; pixelSize: 21 } }
        Text { textFormat: Text.PlainText; text: e.text.slice(e.sure); color: Tokens.faint; font { family: Tokens.face; pixelSize: 21 } }
    }
    Text { visible: !e.text; anchors.verticalCenter: parent.verticalCenter; text: e.hint; color: Tokens.faint; font { family: Tokens.face; pixelSize: 21 } }
    Accessible.role: Accessible.StaticText; Accessible.name: e.text || e.hint
}
