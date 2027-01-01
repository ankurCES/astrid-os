import QtQuick
import Quickshell
import "hits.js" as H

// Astrid's words with lists, tables, links and code. Qt's own Markdown loads the pictures a text names, so a reply could
// carry data out by naming one: here every "<" of the text is escaped and only the few tags written below exist, none of
// which loads anything. A link is opened when it is pressed, and only http and https.
Column {
    id: m
    property string text
    readonly property var parts: split(text)
    readonly property var links: [...new Set(text.match(/https?:\/\/[^\s<>()"'`\]]*[^\s<>()"'`\].,;:!?*_]/gi) ?? [])]
    signal picked(Item part)   // someone marked text in it
    property var look: () => null; signal went()      // what stands in place of a piece's text: {name, note, act}, or null for the text itself; and its row was pressed
    spacing: 10

    function open(url) { if (/^https?:\/\/[^\s]+$/i.test(url)) Quickshell.execDetached(["niri", "msg", "action", "spawn", "--", "firefox", url]) }
    function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;") }
    // Never more than some hundred letters in one pair of marks: without an end, a line full of them would hold up the whole shell
    function strong(s) { return s.replace(/(\*\*|__)(?=\S)(.{1,500}?)\1/g, "<b>$2</b>").replace(/~~(.{1,500}?)~~/g, "<s>$1</s>").replace(/(^|[^\w*])\*(?=[^\s*])(.{1,500}?)\*(?!\w)/g, "$1<i>$2</i>").replace(/(^|[^\w])_(?=\S)(.{1,500}?)_(?!\w)/g, "$1<i>$2</i>") }
    function inline(s) {
        const kept = [], keep = h => "\u0001" + (kept.push(h) - 1) + "\u0001", back = s => s.replace(/\u0001(\d+)\u0001/g, (_, i) => kept[i])
        s = esc(s.replace(/(^|[^`])(`{1,3})(?!`)(.{1,500}?)\2(?!`)/g, (_, before, t, c) => before + keep(`<span style="font-family:'${Tokens.mono}';font-size:14px;color:${Tokens.blue}">${esc(c.trim())}</span>`)))
        s = s.replace(/!?\[([^\]]{0,500})\]\((https?:\/\/[^\s)]{1,2000})(?:\s[^)]{0,500})?\)|https?:\/\/(?:(?!&[lg]t;|&quot;)[^\s\u0001])*[^\s\u0001.,;:!?)\]'*_&]/gi, (all, said, url) => keep(`<a href="${url ?? all}" style="color:${Tokens.gold};text-decoration:none">${url ? strong(said || url) : all}</a>`))
        return back(back(strong(s.replace(/!?\[([^\]]{1,500})\]\(([^)]{0,2000})\)/g, "$1 ($2)"))))   // twice: code inside a link
    }
    // [{code, kind}, {html}]: fenced code is a part of its own, with the word behind the fence, and pieces are counted; everything else is rich text up to the next code or some screens long
    function split(text) {
        const out = [], cells = l => l.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim()), p = (style, s) => `<p style="line-height:140%;margin-top:0;margin-bottom:${style}">${s}</p>`
        let html = "", code = null, fence = null, para = [], table = null, pieces = 0
        const flush = () => { if (para.length) html += p("8px", para.map(inline).join("<br/>")); para = []
            if (table) html += `<table cellspacing="0" cellpadding="6" style="margin-bottom:8px">` + table.rows.map((r, i) => "<tr>" + table.side.map((side, k) => `<td align="${side}" style="padding-right:18px;border-bottom:1px solid ${Tokens.edge};color:${i ? Tokens.ink : Tokens.soft}">${inline(r[k] ?? "")}</td>`).join("") + "</tr>").join("") + "</table>"; table = null }
        const cut = () => { flush(); if (html) out.push({ html }); html = "" }
        const block = open => { out.push(Object.assign({ code: code.join("\n"), kind: fence.kind }, /^(piece|change)$/.test(fence.kind) ? { n: pieces++, open } : {})); code = null }
        const lines = text.replace(/[\u0000-\u0008\u000b-\u001f]/g, "").split("\n")
        for (let i = 0; i < lines.length; i++) {
            const l = lines[i]; let x
            if (code !== null) { if (H.closes(l, fence.mark)) block(false); else code.push(l) }
            else if (x = H.fence(l)) { cut(); fence = x; code = [] }
            else if (table && l.includes("|")) table.rows.push(cells(l))
            else if (l.includes("|") && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] ?? "")) { flush(); table = { rows: [cells(l)], side: cells(lines[++i]).map(c => c.endsWith(":") ? c.startsWith(":") ? "center" : "right" : "left") } }
            else if (!l.trim()) { flush(); if (html.length > 4000) cut() }
            else if (x = l.match(/^(#{1,6})\s+(.*)$/)) { flush(); html += p("6px", `<span style="font-size:${x[1].length < 3 ? 19 : 16}px;font-weight:600">${inline(x[2])}</span>`) }
            else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) flush()
            else if (x = l.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/)) { flush()
                html += `<p style="line-height:140%;margin-top:0;margin-bottom:4px;margin-left:${22 + Math.floor(x[1].length / 2) * 22}px;text-indent:-18px"><span style="color:${Tokens.soft}">${/\d/.test(x[2]) ? x[2] : /^\[ \]/.test(x[3]) ? "☐" : /^\[x\]/i.test(x[3]) ? "☑" : "•"}&nbsp;&nbsp;</span>${inline(x[3].replace(/^\[[ x]\] /i, ""))}</p>` }
            else if (x = l.match(/^\s*>\s?(.*)$/)) { flush(); html += `<p style="line-height:140%;margin-top:0;margin-bottom:4px;margin-left:16px;color:${Tokens.soft}">${inline(x[1])}</p>` }
            else { if (table) flush(); para.push(l.trim()) }
        }
        if (code !== null) block(true); else cut()
        return out
    }

    Repeater {
        model: m.parts.length   // a number, so that a growing reply lays out only its last part again
        Rectangle {
            id: part
            required property int index
            readonly property var one: m.parts[index] ?? ({ html: "" })
            readonly property var piece: "n" in one ? m.look(one) : null
            readonly property bool code: "code" in one && !piece; readonly property string words: piece ? "" : one.code ?? one.html     // a string of its own: what stays the same is not laid out again
            width: m.width; height: piece ? row.height : said.height + (code ? 20 : 0); radius: Tokens.row; color: code ? Tokens.raise : "transparent"
            Loader {
                id: row
                active: !!part.piece?.name; height: active ? 38.5 : 0; x: -10; width: m.width + 20
                sourceComponent: Hit {
                    text: part.piece.name; note: part.piece.note; activeFocusOnTab: !!part.piece.act; chosen: activeFocus
                    onPressed: if (part.piece.act) { part.piece.act(); m.went() }
                    function once(event) { if (!event.isAutoRepeat) pressed() }
                    Keys.onReturnPressed: event => once(event); Keys.onEnterPressed: event => once(event); Keys.onSpacePressed: event => once(event)
                }
            }
            TextEdit {
                id: said
                visible: !part.piece
                x: part.code ? 12 : 0; y: part.code ? 10 : 0; width: part.width - 2 * x
                readOnly: true; selectByMouse: true; activeFocusOnPress: false; persistentSelection: true; wrapMode: TextEdit.Wrap
                textFormat: part.code ? TextEdit.PlainText : TextEdit.RichText; text: part.words
                color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; font { family: part.code ? Tokens.mono : Tokens.face; pixelSize: part.code ? 13 : 15 }
                onSelectedTextChanged: if (selectedText) m.picked(said)
                onLinkActivated: url => m.open(url)
                Accessible.role: Accessible.StaticText; Accessible.name: getText(0, length)
                HoverHandler { cursorShape: said.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
            }
        }
    }
}
