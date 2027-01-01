import QtQuick
import Quickshell
import ".."

// Field: what you type or choose. A sum follows each key, a source only when you pause: nothing looks up half a name
Part {
    id: p
    readonly property string kind: d.kind ?? "text"; readonly property bool picks: kind === "file" || kind === "folder"; readonly property bool counts: /^(number|money|minutes)$/.test(kind)
    readonly property bool has: d.value !== undefined && d.value !== null && d.value !== ""
    readonly property string said: saying(d)
    // Of d, not of what follows from it: where `d` has just changed, that is still the old one
    function saying(d) { const v = String(d.value ?? ""); return !v ? "" : /^(file|folder)$/.test(d.kind) ? v.replace(Quickshell.env("HOME") + "/", "").replace(/\/$/, "").split("/").slice(-2).join("/") : d.words ?? v }
    readonly property string hint: ({ number: "Type a number", money: "Type an amount", minutes: "Type minutes", date: "Type a date", time: "Type a time", file: "Choose a file", folder: "Choose a folder", place: "Type a town", site: "Type a site" })[kind] ?? "Type here"
    readonly property var homes: ({ picture: "Pictures", video: "Videos", sound: "Music", text: "Documents" })      // where such files mostly are
    property bool wrong: false
    implicitHeight: 42
    function plain(d) { return /^(date|time)$/.test(d.kind) ? saying(d) : String(d.value ?? "") }     // as it is typed, without its unit
    function begin(t) { if (picks || dead) return false; input.forceActiveFocus(); input.text = t; input.cursorPosition = t.length; input.textEdited(); return true }
    // In the US way in, in the way of the text out: "17:00", "2027-06-05"
    function understood(t) {
        t = t.trim(); let m
        if (!t) return null
        if (counts) { t = t.replace(/[$,\s]/g, ""); return /^-?(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : undefined }
        const two = n => String(n).padStart(2, "0")
        if (kind === "time") return (m = /^(\d{1,2})(?::(\d\d))?\s*(?:([ap])\.?\s*m?\.?)?$/i.exec(t)) && (m[2] ?? 0) < 60 && (m[3] ? m[1] >= 1 && m[1] <= 12 : m[1] < 24 && !!m[2]) ? two(m[3] ? m[1] % 12 + (/p/i.test(m[3]) ? 12 : 0) : m[1]) + ":" + (m[2] ?? "00") : undefined
        if (kind === "date") {
            const now = new Date(); let y, mo, da
            if (m = /^(\d{4})-(\d\d?)-(\d\d?)$/.exec(t)) [y, mo, da] = [m[1], m[2], m[3]].map(Number)
            else if (m = /^(\d\d?)\/(\d\d?)(?:\/(\d{4}|\d\d))?$/.exec(t)) [mo, da, y] = [Number(m[1]), Number(m[2]), m[3] ? Number(m[3]) + (m[3].length === 2 ? 2000 : 0) : 0]
            else if (m = /^([a-z]{3})[a-z]*\.?\s+(\d\d?)(?:,?\s+(\d{4}))?$/i.exec(t)) [mo, da, y] = [("jan feb mar apr may jun jul aug sep oct nov dec".indexOf(m[1].toLowerCase()) + 4) / 4, Number(m[2]), Number(m[3] ?? 0)]
            if (!mo) return undefined
            if (!y) { y = now.getFullYear(); if (new Date(y, mo - 1, da, 23, 59) < now) y++ }     // without a year the next one is meant
            const d = new Date(y, mo - 1, da); return d.getMonth() === mo - 1 && d.getDate() === da ? y + "-" + two(mo) + "-" + two(da) : undefined
        }
        return t
    }
    function take(done) { pause.stop(); const v = understood(input.text); wrong = v === undefined && done; if ((v ?? null) !== (d.value ?? null)) card.set(name, v ?? null) }
    onDChanged: {
        const v = String(d.value ?? ""), other = input.shows !== v; input.shows = v; if (v) wrong = false
        if (!input.activeFocus) { if (!wrong) { input.text = saying(d); input.cursorPosition = 0 } } else if (other && (understood(input.text) ?? null) !== (d.value ?? null)) input.text = plain(d)
    }
    Timer { id: pause; interval: 700; onTriggered: p.take(false) }

    Part.Say { height: parent.height; verticalAlignment: Text.AlignVCenter; width: Math.min(implicitWidth, p.width * 0.5); text: p.label; font.pixelSize: 15; Accessible.ignored: true }
    Rectangle { anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: p.width * 0.48; height: 34; radius: Tokens.row; color: Tokens.raise; border { width: p.wrong || input.activeFocus || chooser.activeFocus ? 2 : 0; color: p.wrong ? Tokens.rose : Tokens.gold } }
    TextInput {
        id: input
        property string shows
        visible: !p.picks; enabled: visible && !p.dead; focus: visible; activeFocusOnTab: visible; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } width: p.width * 0.48 - 24; horizontalAlignment: TextInput.AlignRight; clip: true; selectByMouse: true; maximumLength: 2000
        // what is longer than its place ends in dots while nobody types in it
        readonly property bool cut: !activeFocus && contentWidth > width
        color: cut ? "transparent" : Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; font { family: p.counts ? Tokens.mono : Tokens.face; pixelSize: p.counts ? 14 : 15 }
        cursorDelegate: Rectangle { width: 1; color: Tokens.ink; visible: input.activeFocus }     // Qt's own blinks and draws all the time
        onTextEdited: { p.wrong = false; if (p.counts) p.take(false); else pause.restart() }
        onActiveFocusChanged: { if (activeFocus) { if (!p.wrong) text = p.plain(p.d); selectAll() } else { p.take(true); if (!p.wrong) { text = p.said; cursorPosition = 0 } deselect() } }
        onAccepted: { p.take(true); if (!p.wrong) p.card.go(true) }
        Accessible.role: Accessible.EditableText; Accessible.name: p.label
        Text { visible: input.cut; anchors.fill: parent; elide: Text.ElideRight; text: input.text; textFormat: Text.PlainText; color: Tokens.ink; font: input.font; Accessible.ignored: true }
        Text { visible: !input.text; anchors.fill: parent; horizontalAlignment: Text.AlignRight; text: p.hint; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
    }
    Item {
        id: chooser
        visible: p.picks; enabled: visible && !p.dead; activeFocusOnTab: visible; focus: visible; anchors.fill: parent
        property bool hers: false; function held() { return !!Niri.field?.held }
        function ask() { hers = held(); dialog.setSource("Dialog.qml", { folder: p.kind === "folder", holds: p.d.holds ?? "", start: !p.has && p.d.holds in p.homes ? p.card.url(Quickshell.env("HOME") + "/" + p.homes[p.d.holds]) : p.card.url(!p.has ? Quickshell.env("HOME") : p.kind === "folder" ? p.d.value : p.d.value.replace(/\/[^\/]*$/, "")) }) }
        Keys.onReturnPressed: e => { if (!e.isAutoRepeat) ask() } Keys.onEnterPressed: e => { if (!e.isAutoRepeat) ask() } Keys.onSpacePressed: e => { if (!e.isAutoRepeat) ask() }
        Accessible.role: Accessible.Button; Accessible.name: p.label + ", " + (p.said || p.hint); Accessible.onPressAction: ask()
        Part.Say { anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, p.width * 0.48 - 24); elide: Text.ElideLeft; text: p.said || p.hint; color: p.has || over.containsMouse ? Tokens.ink : Tokens.soft; font.pixelSize: 15; Accessible.ignored: true }
        MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { chooser.forceActiveFocus(); chooser.ask() } }
    }
    Loader { id: dialog; onLoaded: item.open(); Connections { target: dialog.item; function onChosen(path) { p.card.hers[p.name] = chooser.hers || chooser.held(); p.card.set(p.name, path); p.card.commit() } function onDone() { dialog.source = "" } } }
}
