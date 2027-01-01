import QtQuick
import "hits.js" as H

// The text of a sheet, as one types it. Letters wrap; code has numbers, colors, and scrolls sideways. What came from outside is only ever plain text
Item {
    id: e
    property var body: ({}); property real head: 0; property real low: 0; property real aside: 0; property real across: 0        // what of it is seen, and how wide the sheet is
    readonly property bool code: !/^(plain|markdown)$/.test(body.kind ?? "plain"); readonly property alias input: t; property bool setting: false
    signal typed(); signal changed(); signal moved(); signal pressed(var event)
    width: code ? Math.max(across, 46 + t.width) : across; height: Math.max(firm, t.y * 2 + Math.max(24, t.contentHeight)); property real firm: 0
    // The same letters with the lines 24 px high, see airy: Qt's editor asks the font for that
    FontLoader { id: mono; source: "code.ttf" } FontLoader { id: face; source: "letters.ttf" }
    FontMetrics { id: wide; font: t.font }

    TextEdit {
        id: t
        x: e.code ? 46 : 24; y: e.code ? 0 : 7; width: e.code ? e.room : Math.max(120, Math.min(wide.advanceWidth("0") * 72, e.across - 16) - 26)
        textFormat: TextEdit.PlainText; horizontalAlignment: e.code ? TextEdit.AlignLeft : undefined; wrapMode: e.code ? TextEdit.NoWrap : TextEdit.WrapAtWordBoundaryOrAnywhere; readOnly: e.body.fixed ?? false; selectByMouse: true; persistentSelection: true
        font { family: e.code ? mono.name || Tokens.mono : face.name || Tokens.face; pixelSize: e.code ? 14 : 15 } color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; tabStopDistance: wide.advanceWidth("0") * 4
        cursorDelegate: Item { visible: t.activeFocus && t.Window.active; Rectangle { y: 3; width: 2; height: 18; color: Tokens.gold } }
        onTextEdited: e.typed(); onCursorVisibleChanged: if (cursorVisible) Qt.callLater(() => t.cursorVisible = false)        // ours does not blink. Qt's own would draw the window twice a second for nothing
        onTextChanged: { e.stale(); if (!e.setting) { e.shift(); e.changed() } }        // also when a color changes, so it says only that something may be new
        onCursorRectangleChanged: { if (e.code && cursorRectangle.x > e.room - 60) e.room = Math.ceil(cursorRectangle.x / 800 + 1) * 800; if (!e.setting) e.moved() }
        Accessible.name: "Text"; Keys.onPressed: event => e.pressed(event)
    }
    // Its width is set in large steps and never follows the text: Qt would lay out all lines anew at each key
    property real room: 800
    function fit(text) { let most = 0, at = 0; for (let i; (i = text.indexOf("\n", at)) >= 0; at = i + 1) most = Math.max(most, i - at); room = Math.max(Math.ceil(across / 800), Math.ceil((Math.max(most, text.length - at) * wide.advanceWidth("0") + 60) / 800)) * 800 }

    // ---- lines, counted from 1. As a rule each is 24 px high; where one wraps or has a letter of another font, Qt is asked
    readonly property bool even: code && Math.abs(t.contentHeight - t.lineCount * 24) < 1; property int turn: 0; readonly property var memo: ({ starts: null })      // turn: whoever asked for a line asks again when it changes
    function stale() { memo.starts = null; turn++ }
    function begins() { if (turn < 0 || memo.starts) return memo.starts; const s = t.text, l = [s[0] === ltr ? 1 : 0]; for (let i = -1; (i = s.indexOf("\n", i + 1)) >= 0;) l.push(i + 1); return memo.starts = l }
    function lineAt(pos) { if (even) return Math.floor(t.positionToRectangle(pos).y / 24) + 1; const s = begins(); let a = 0, b = s.length; while (b - a > 1) { const m = a + b >> 1; s[m] <= pos ? a = m : b = m } return a + 1 }
    function count() { return even ? t.lineCount : begins().length }
    function startOf(line) { const s = begins(); return line > s.length ? t.length : s[Math.max(0, line - 1)] }
    function yOf(line) { if (even) return t.y + (line - 1) * 24; if (line > begins().length) return t.y + t.contentHeight; return t.y + t.positionToRectangle(startOf(line)).y }
    function lineText(line) { return t.getText(startOf(line), line < begins().length ? startOf(line + 1) - 1 : t.length) }
    readonly property int line: { const r = t.cursorRectangle; return even ? Math.floor(r.y / 24) + 1 : lineAt(t.cursorPosition) }

    // Qt gives the whole text the direction of its first letter. Code goes from left to right, whatever its first comment is written in: then a mark that nobody sees stands before it, and it is never kept
    readonly property string ltr: "\u200e"
    function words() { return code && t.text.includes(ltr) ? t.text.replace(/\u200e/g, "") : t.text }
    function ours(text) { return code && /^[^A-Za-z\u00aa-\u058f\u0900-\u1fff\u2c00-\ud7ff\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]*[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]/.test(text.slice(0, 2000)) ? ltr + text : text }

    // ---- another text from the clerk: only what is different is changed, so the cursor, the way back and what one looks at stay
    function set(text, anew) {
        setting = true
        if (anew || !t.length) { memo.starts = null; t.text = ours(text); t.cursorPosition = startOf(1); if (code) fit(text) }
        else { const a = words().split("\n"), b = text.split("\n"); swap(a, 0, a.length, b, 0, b.length, lineAt(t.cursorPosition) - 1); if (code) fit(text) }
        setting = false; stale(); lines = count()
    }
    function swap(a, i, j, b, k, m, cur) {        // from the end to the beginning, so the places before stay right
        while (i < j && k < m && a[i] === b[k]) { i++; k++ }
        while (i < j && k < m && a[j - 1] === b[m - 1]) { j--; m-- }
        if (i === j && k === m) return
        if (i <= cur && cur < j) { let n = -1; for (let x = k; x < m; x++) if (b[x] === a[cur] && (n < 0 || Math.abs(x - cur) < Math.abs(n - cur))) n = x; if (n >= 0) { swap(a, cur + 1, j, b, n + 1, m, -1); return swap(a, i, cur, b, k, n, -1) } }
        const s = begins(), last = j === s.length, news = b.slice(k, m).join("\n"); memo.starts = null
        if (i === j) { const at = t.cursorPosition, end = last && at === t.length; t.insert(last ? t.length : s[i], last ? "\n" + news : news + "\n"); if (end) t.cursorPosition = at }        // what comes below the word that is being written does not take the cursor along
        else if (k === m) t.remove(last && i ? s[i] - 1 : s[i], last ? t.length : s[j])
        else { const z = last ? t.length : s[j] - 1, f = x => x >= z ? x + news.length - z + s[i] : Math.min(x, s[i] + news.length), a = f(t.selectionStart), b = f(t.selectionEnd), c = f(t.cursorPosition); t.select(s[i], z); t.cursorSelection.text = news; c === a ? t.select(b, a) : t.select(a, b) }        // one step on the way back: between two of them the lines are gone
        stale()
    }
    function put(from, to, text) { t.select(from, to); t.cursorSelection.text = text; typed() }        // one step on the way back, not two

    // ---- her lines and the marks. Between two answers of the clerk they move with what is typed above them
    property var gold: body.gold ?? []; property var marks: body.marks ?? []; property int lines: 1
    function shift() { const n = count(), d = n - lines, at = lineAt(t.cursorPosition) - Math.max(0, d); lines = n; if (d) { gold = gold.map(([a, b]) => a > at ? [a + d, b + d] : [a, b >= at && b >= a ? b + d : b]); marks = marks.map(([l, how, words]) => [l > at ? l + d : l, how, words]) } }
    // Her lines as she left them. Where a letter of one's own was typed into one, Ctrl+Z takes that back first
    property var hers: []; function came(l) { gold = l; hers = [].concat(...l.map(([a, b]) => Array.from({ length: Math.max(1, b - a + 1) }, (_, i) => lineText(a + i)))) }
    readonly property bool pure: golden(line) && hers.includes(lineText(line))
    function golden(line) { return gold.some(([a, b]) => line >= a && line <= Math.max(a, b)) }
    function markAt(line) { return marks.find(m => m[0] === line)?.[2] ?? "" }
    // F8: failures, changes and finds, each as a place in the text
    property string seek; property bool exact: false; readonly property var finds: { const out = [], q = exact ? seek : seek.toLowerCase(); if (q) { const s = exact ? t.text : t.text.toLowerCase(); for (let i = -1; (i = s.indexOf(q, i + 1)) >= 0 && out.length < 5000;) out.push(i) } return out }
    function next(back, out) {        // out: behind the last failure of this file comes another file, and nothing here
        const all = finds.map(p => [p, seek.length]).concat(marks.map(m => [startOf(m[0]), 0]), gold.map(g => [startOf(g[0]), 0])).sort((a, b) => a[0] - b[0]), now = t.selectedText ? t.selectionStart : t.cursorPosition
        const to = (back ? all.filter(p => p[0] < now).pop() : all.find(p => p[0] > now)) ?? (out && marks.some(m => m[1] === "bad") ? null : all[back ? all.length - 1 : 0]); if (to) show(to[0], to[1]); return !!to
    }
    function becomes(text) { if (t.selectedText === seek) put(t.selectionStart, t.selectionEnd, text); const at = t.cursorPosition, to = finds.find(p => p >= at) ?? finds[0]; if (to !== undefined) show(to, seek.length) }
    function become(text) { const from = t.text.indexOf(seek), to = t.text.lastIndexOf(seek) + seek.length; if (from < 0) return 0; const l = t.getText(from, to).split(seek); put(from, to, l.join(text)); return l.length - 1 }
    function show(pos, long) { if (long) t.select(pos, pos + long); else { t.deselect(); t.cursorPosition = pos } }

    // ---- keys of an editor
    readonly property string sign: /^(python|bash|sh|zsh|fish|ruby|perl|r|yaml|toml|makefile|cmake|dockerfile|ini.*|conf.*|elixir|julia)$/i.test(body.kind ?? "") ? "#" : /^(sql.*|lua|haskell|ada)$/i.test(body.kind ?? "") ? "--" : "//"
    function blank() {        // how far this file sets a line in: what comes most
        const s = t.getText(0, Math.min(t.length, 20000)), n = {}; let last = 0; if (/^\t/m.test(s) || /^(go|makefile)$/i.test(body.kind ?? "")) return "\t"
        for (const l of s.split("\n")) if (l.trim()) { const d = l.search(/[^ ]/); if (d - last > 1) n[d - last] = (n[d - last] ?? 0) + 1; last = d }
        return " ".repeat(Object.keys(n).sort((a, b) => n[b] - n[a])[0] ?? 4)
    }
    function span() { const some = t.selectedText !== "", a = lineAt(t.selectionStart), z = lineAt(t.selectionEnd), b = some && z > a && t.selectionEnd === startOf(z) ? z - 1 : z; return { some, a, b, from: startOf(a), to: startOf(b) + lineText(b).length } }        // the chosen lines, or the one with the cursor
    function each(change) {
        const { some, from, to } = span(), old = t.getText(from, to).split("\n"), now = change(old), at = t.cursorPosition, d = now[0].length - old[0].length
        if (now.join("\n") === old.join("\n")) return
        put(from, from + old.join("\n").length, now.join("\n")); if (some) t.select(from, from + now.join("\n").length); else t.cursorPosition = Math.max(from, at + d)
    }
    function indent(back) { if (!back && !t.selectedText) return put(t.cursorPosition, t.cursorPosition, blank()); const b = blank(), out = new RegExp("^(\t| {1," + (b === "\t" ? 4 : b.length) + "})"); each(l => l.map(x => back ? x.replace(out, "") : x && b + x)) }
    function comment() { each(l => { const full = l.filter(x => x.trim()), off = full.length > 0 && full.every(x => x.trim().startsWith(sign)), in_ = Math.min(...full.map(x => x.search(/\S/))); return l.map(x => !x.trim() ? x : off ? x.replace(new RegExp("^(\\s*)" + sign + " ?"), "$1") : x.slice(0, in_) + sign + " " + x.slice(in_)) }) }
    function enter() { const at = t.selectionStart, l = lineText(lineAt(at)).slice(0, at - startOf(lineAt(at))), gap = l.match(/^[ \t]*/)[0]; put(at, t.selectionEnd, "\n" + gap + (/[:{(\[]\s*$/.test(l) && !l.trim().startsWith(sign) ? blank() : "")) }
    // What a hand does in code without a thought. True: it was one of these
    function hands(k, ctrl, shift, alt) {
        const from = startOf(line), l = lineText(line), at = t.cursorPosition, gap = l.match(/^[ \t]*/)[0].length, up = k === Qt.Key_Up, was = [t.selectionStart, t.selectionEnd]; let by = 0
        if (k === Qt.Key_Home && !ctrl && !alt) { const to = at === from + gap ? from : from + gap; if (shift) t.moveCursorSelection(to); else { t.deselect(); t.cursorPosition = to } return true }
        if (t.readOnly) return false
        if (k === Qt.Key_Backspace && !ctrl && !alt && !t.selectedText && at > from && at <= from + gap) { put(at - Math.max(1, Math.min(l.slice(0, at - from).match(/ *$/)[0].length, (at - from - 1) % blank().length + 1)), at, ""); return true }
        const r = span(), mine = t.getText(r.from, r.to)
        if (alt && shift && (up || k === Qt.Key_Down)) { put(r.to, r.to, "\n" + mine); by = up ? 0 : mine.length + 1 }
        else if (alt && (up || k === Qt.Key_Down)) { const n = up ? r.a - 1 : r.b + 1; if (n < 1 || n > count()) return true; const o = lineText(n), a = startOf(n); if (up) put(a, r.to, mine + "\n" + o); else put(r.from, a + o.length, o + "\n" + mine); by = (up ? -1 : 1) * (o.length + 1) }
        else if (ctrl && shift && k === Qt.Key_K) { const last = r.b === count(); put(r.from - (last && r.a > 1), r.to + !last, ""); return true }
        else return false
        t.select(...was.map(x => Math.min(t.length, x + by))); return true
    }
    function word() { const l = lineText(line), at = t.cursorPosition - startOf(line); return t.selectedText || (l.slice(0, at).match(/[\w$]*$/)[0] + l.slice(at).match(/^[\w$]*/)[0]) }

    // ---- what is drawn beside it
    Repeater {
        model: e.gold.filter(([a, b]) => e.yOf(a) < e.low && e.yOf(Math.max(a, b) + 1) > e.head)
        Rectangle { required property var modelData; readonly property int from: modelData[0]; readonly property int to: modelData[1]; readonly property real edge: e.code || to < from ? 0 : 3; x: e.code ? e.aside : 8; y: e.yOf(from) - edge - (to < from ? 3 : 0); width: 2; height: to < from ? 6 : e.yOf(to + 1) - e.yOf(from) + edge * 2; color: Tokens.gold; z: 2 }
    }
    Repeater {
        model: e.code ? [] : e.marks
        Rectangle { required property var modelData; x: 8; y: e.yOf(modelData[0]); width: 2; height: 24; color: modelData[1] === "bad" ? Tokens.rose : Tokens.good }
    }
    Rectangle { visible: e.code && (!Tokens.glass || e.aside > 0); x: e.aside; width: 42; y: e.head; height: e.low - e.head; color: Tokens.full }
    Repeater {
        id: numbers; readonly property int first: !e.code ? 0 : e.even ? Math.max(0, Math.floor(e.head / 24)) : Math.max(0, e.lineAt(t.positionAt(0, e.head)) - 1)
        model: e.code ? Math.ceil((e.low - e.head) / 24) + 2 : 0
        Text {
            required property int index; readonly property int n: numbers.first + ((index - numbers.first) % numbers.count + numbers.count) % numbers.count + 1; readonly property var mark: e.marks.find(m => m[0] === n)
            visible: n <= e.lines; x: e.aside; y: visible ? e.yOf(n) : 0; width: 30; height: 24; horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter; text: n; color: !mark ? n === e.line ? Tokens.ink : Tokens.faint : mark[1] === "bad" ? Tokens.rose : Tokens.good; font { family: Tokens.mono; pixelSize: n > 999 ? 11 : 14 }
        }
    }
    // The colors, by night and by day. Where the highlighter is not installed the text has the one of all text
    property var paint: null; property string worn
    function color() {
        if (worn === body.kind) return; worn = body.kind        // once, as this clears the way back
        if (!code) { if (paint) paint.textEdit = null; return }
        try { paint = paint ?? Qt.createQmlObject('import org.kde.syntaxhighlighting; SyntaxHighlighter { function wear(kind, edit) { const d = Repository.definitionForName(kind); definition = d.name ? d : Repository.definitionForFileName("x." + kind); textEdit = edit } function shine(light) { const t = Repository.theme(light ? "Astrid Day" : "Astrid"); theme = t.name ? t : Repository.defaultTheme(light ? Repository.LightTheme : Repository.DarkTheme) } }', e) } catch (x) { return }
        const text = t.text, at = t.cursorPosition; setting = true; firm = height; t.text = ""; paint.shine(Tokens.light); paint.wear(body.kind, t); t.text = text; t.cursorPosition = at; firm = 0; setting = false; stale()        // with the letters in it Qt would lay out all lines anew for each one that gets its colors
    }
    Connections { target: Tokens; function onLightChanged() { if (!e.paint?.textEdit) return; e.setting = true; e.paint.shine(Tokens.light); e.setting = false; e.stale() } }
}
