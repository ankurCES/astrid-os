.pragma library
// The language of pieces: reads a text, checks every line of it, and says what is to be drawn, read and done.
// No Qt, no clock, no files, no network. What a text says never becomes code: it is taken apart into nodes, and only nodes that
// this file made count as something to work out or to press. The tables T come from tables.js. Checked by pieces/check-language
// The way of parsing and of merging statements by name is from Microsoft FreeHand, canvas.js: MIT License,
// Copyright (c) Microsoft Corporation, the whole text in THIRD_PARTY.md
//
// read(text, T, open) → piece: {title, root, text, order, parts, sources, controls, keeps, alerts, page, scripts, faults}. open: she still writes it.
//   `parts.root` is the Card itself, its `kids` stand below each other. `order` holds
//   every part once, a Row right before its kids. A part written inside a list gets a name of its own: now = Row([Stat("Down", n.down)])
//   holds the part "now_Down". {part: ""} = not there yet, or it could not be made; then `words` of shown() says so.
//   faults: [[NAME, SENTENCE, LINE]]. cut: the text ends in the middle of its last line. A last line without a line end counts only if
//   it is a whole Name(...), so give the text of a file with a line end at its end.
//
// What stands in env.typed (and in the keeper's `values`, and what `chose` sends), by the part or Keep of that name
//   Field   number money minutes: a number. text place site file folder: a text. date time: "2027-06-05", "17:00", "2027-06-05 17:00"
//   Choice  one of its options.   Slider  a number.   List  [{words, done}].   Keep  [{when: UNIX, COLUMN: VALUE}]
//   Timer   {minutes, until: UNIX or 0, left: SECONDS when stopped, rang: UNIX or 0}.   Hours  {since: UNIX or 0, spans: [[FROM, TO]]}
//
// shown(piece, NAME, env): in every part  part  label  mark ("" | "not measured" | "from Bill")  old (seconds, 0 = fresh)  silent (WHY | "")
//   need ("Choose a folder" | "Waits for your yes: HOST" | "")  wait (true: no answer yet)  press ("Close firefox" | "")  words
//   Card      title  foot ("Traffic of this computer, every second")        Box  title  foot  gives {NAME: a value or {file}}  does {NAME: WORDS}
//   Row       nothing more, see parts[NAME].kids
//   Text      words
//   Stat      figure ("41.2")  unit ("Mbit/s")  note
//   State     on (true | false | null)  words (yes or no)
//   Progress  figure  unit  of ("954 GB")  share (0 to 1)
//   Trend     figure  unit  value (number | null)  raw ("bit/s", for say())  at (UNIX of the reading)  minutes     the view keeps the past
//   Chart     shape  weight  rows [{name, value (number | null), words}]  more ("1,204 more" | "")
//   Table     columns [{name, title, right}]  rows [{cells [words], id, row}]  more  rest ("Not known by program: 41 Mbit/s" | "")
//             `row` is what act() and press() take as their last word: hand back the very same one
//   Lines     words (at most the last 20,000 letters)
//   Picture   file
//   Map       rows [{name, words, at: [EAST, SOUTH] in metres, row}]  more  words ("6 on the map")      act() and press() take `row`, as in a Table
//   Camera    device ("/dev/video0" | "": it rests, and `need` says why)
//   Time      figure  unit  until (UNIX, for left and gone; else 0)
//   Link      words (the host)  to
//   Button    kind ("free" | "told" | "asked" | "held")  words (what will happen, below the button: "Writes 24 copies … The originals stay." | "")
//   Field     kind  value (as in typed, null = empty)  words (as people read it)
//   Choice    options  value
//   Slider    from  to  step  value  words
//   List      rows [{words, done}]  more
//   Timer     minutes  figure ("11:42")  share (0 to 1, what is left)  running  until  rang  words ("Rang at 2:14 PM" | "")
//   Hours     since  running  figure ("1:12:05", else today)  today  week (words)
//
// value() gives a text, a number, true or false, a time in Unix seconds, a list of rows, or one of four signs: {wait: true}, {need: "Choose a
//   folder"}, {ask: "Waits for your yes: HOST"}, {silent: WHY}, the bare reason. For a source that waits for a yes the keeper sends {silent: "Waits for your yes: HOST"}.
// act() of a Box: act(piece, "root", env, null, "save"). For a control that acts, env.typed holds the new value already.
//   A Timer, List or Keep as an argument is its name; `typed` then holds a Timer's minutes: {timer: "t"}, {t: 12}.
//   A file, folder and process are texts that the keeper made: it gives and gets back the same ones. A point is [EAST, SOUTH, WHAT STANDS THERE], good to a
//   kilometre: it is only drawn and opened, and becomes neither words nor an address, for all that a piece says may be read by a model. One field that can not be read may stand
//   in a reading as {silent: WHY}. The key of web, serial and own ends with the title, as their yes and their script belong to one piece.
// env.pace: seconds between two looks at least (5 at rest, 15 at rest on battery), so that nothing turns faint only because it is read less often.
// meets(text, change, typed, T) → typed after the change of `text` by `change`: what was typed stays, unless the change says another start.
// Limits: 32,000 letters, 300 statements, 10,000 nodes, 60 deep, 200 rows of 8 fields in all tables, charts and lists together

const MOST = { letters: 32000, page: 512 * 1024, lines: 300, nodes: 10000, deep: 60, rows: 200, fields: 8, points: 500, steps: 200000, faults: 20 }
const MADE = Symbol("made"), SIGNS = Symbol("sign")      // the mark on every node the parser made, and on every sign of a missing reading. A reading is JSON, which can hold no symbol, so none passes for one (a WeakSet would do as well, but Qt 6.11 and 6.12 fall over it)
const map = () => Object.create(null)            // names come from the text: "constructor" is a name like any other
const own = (o, k) => o !== null && typeof o === "object" && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : undefined
const isRef = e => e.k === "ref" && !e.path.length
const list = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1]
const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u2028-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb]|\udb40[\udc00-\udfff]/g
const line = (t, n) => String(t).slice(0, 5000).replace(UNSEEN, "").replace(/\s+/g, " ").trim().slice(0, n || 300)

// ---- taking a text apart -------------------------------------------------------------------------------------------------------
const NAME = /^\s*([A-Za-z_]\w*)\s*=(?!=)/, HEAD = /^--- ([A-Za-z_]\w*)[ \t]*$/
const TOKEN = /[ \t\n\u00a0]+|(\d+(?:\.\d+)?)|([A-Za-z_]\w*)|(===|!==|==|!=|>=|<=|&&|\|\||[-+*\/<>()\[\]{}?:,.!@])/y
const CLOSE = { "\"": "\"", "'": "'", "\u201c": "\u201d\u201c\"", "\u201d": "\u201d\u201c\"", "\u201e": "\u201c\u201d\"", "\u2018": "\u2019\u2018'", "\u2019": "\u2019\u2018'" }
const ESCAPE = { n: "\n", t: "\t" }

// The words and signs of one more line of a statement, each as [kind, value, from, to]; kind is s, n, w or the sign itself
function lex(k, more) {
    const from = k.src.length; k.src += more
    for (let i = from; i < k.src.length;) {
        const c = k.src[i], close = CLOSE[c]
        if (c === "#" || c === "/" && k.src[i + 1] === "/") { k.end = i; break }          // a remark to the end of the line
        if (close) {
            let j = i + 1, out = ""
            for (; j < k.src.length && !close.includes(k.src[j]); j++) {
                if (k.src[j] !== "\\") { out += k.src[j]; continue }
                const x = k.src[++j], u = x === "u" && /^[0-9a-fA-F]{4}/.exec(k.src.substr(j + 1, 4))
                if (u) { out += String.fromCharCode(parseInt(u[0], 16)); j += 4 } else out += ESCAPE[x] || x || ""
            }
            if (j >= k.src.length) { k.bad = k.bad || "a closing \" is missing"; k.cut = true; break }
            if (c !== "\"") k.mended = true
            k.toks.push(["s", out, i, i = j + 1]); continue
        }
        TOKEN.lastIndex = i
        const m = TOKEN.exec(k.src)
        if (!m) { k.bad = k.bad || "unexpected " + line(c); break }
        i = TOKEN.lastIndex
        if (m[1]) k.toks.push(["n", Number(m[1]), m.index, i]); else if (m[2]) k.toks.push(["w", m[2], m.index, i])
        else if (m[3]) { k.toks.push([m[3], m[3], m.index, i]); if ("([{".includes(m[3])) k.open++; else if (")]}".includes(m[3])) k.open-- }
    }
    return k
}

// A text as its lines: {raw} for what is no statement, {name, toks, …} for what is one; then the page and the scripts
function apart(text) {
    text = String(text).replace(/\r\n?/g, "\n")
    const first = /^--- [A-Za-z_]\w*[ \t]*$/m.exec(text), rest = first ? text.slice(first.index) : "", out = { items: [], rest, page: "", scripts: map() }
    const all = (first ? text.slice(0, first.index) : text).slice(0, MOST.letters + 1).split("\n")
    for (let i = 0; i < all.length; i++) {
        const m = NAME.exec(all[i]), at = i + 1
        if (!m) { out.items.push({ raw: all[i], line: at, wrong: !!all[i].trim() && !/^\s*(#|\/\/)/.test(all[i]) }); continue }
        const k = lex({ name: m[1], src: "", toks: [], open: 0, line: at }, all[i].slice(m[0].length)), one = i
        while (k.open > 0 && !k.bad && i + 1 < all.length && all[i + 1].trim() && !NAME.test(all[i + 1])) lex(k, "\n" + all[++i])
        k.raw = all.slice(one, i + 1).join("\n"); k.last = i === all.length - 1 && !rest
        if (i > one) k.mended = true
        // The last line of a text that is still coming, or that was cut off: "n.down" may have been meant to go on. Only Name(...) can not
        const t = k.toks
        k.cut = k.cut || !t.length || k.last && !(t[0][0] === "w" && /^[A-Z]/.test(t[0][1]) && t.length > 2 && t[1][0] === "(" && t[t.length - 1][0] === ")" && k.open === 0)
        if (!k.last && k.open > 1) k.bad = k.bad || k.open + " brackets are not closed"
        out.items.push(k)
    }
    for (let i = out.items.length - 1, k; (k = out.items[i]) && (k.name || !k.raw.trim()); i--) if (k.name) { k.tail = !rest; break }       // nothing follows it
    for (let at = 0, m; at < rest.length;) {
        const end = rest.indexOf("\n", at) < 0 ? rest.length : rest.indexOf("\n", at); m = HEAD.exec(rest.slice(at, end))
        const next = /\n--- [A-Za-z_]\w*[ \t]*(?=\n|$)/g; next.lastIndex = end; const n = next.exec(rest), stop = n ? n.index + 1 : rest.length
        if (m[1] === "page") out.page = rest.slice(end + 1, stop); else out.scripts[m[1]] = rest.slice(end + 1, stop)
        at = stop
    }
    return out
}

// The names a statement speaks of, also those in braces inside its texts. No field reads (n.down), no keys ({top: 5})
function names(k) {
    const out = [], t = k.toks
    t.forEach((x, i) => {
        if (x[0] === "w" && !(i && t[i - 1][0] === ".") && !(t[i + 1] && t[i + 1][0] === ":" && i && /[{,]/.test(t[i - 1][0]))) out.push(x[1])
        else if (x[0] === "s" && x[1].includes("{")) for (const b of x[1].match(/\{[^{}]*\}/g) || []) for (const w of b.match(/\.?[A-Za-z_]\w*/g) || []) if (w[0] !== ".") out.push(w)
    })
    return out
}

// One statement, or what stands in braces, as nodes. Throws {say: what is wrong}
const LEVEL = [["or"], ["and"], ["==", "!=", ">=", "<=", ">", "<"], ["+", "-"], ["*", "/"]], SAME = { "||": "or", "&&": "and", "===": "==", "!==": "!=" }
function parse(k, count) {
    const t = k.toks; let i = 0, deep = 0
    const no = w => { throw { say: w } }, is = s => i < t.length && t[i][0] === s
    const eat = s => is(s) && !!++i, unexpected = () => no(i < t.length ? "unexpected " + line(k.src.slice(t[i][2], t[i][3]), 20) : "it ends in the middle")
    function node(kind, from, o) {
        if (++count.n > MOST.nodes) no("the piece is too large")
        o.k = kind; o.at = from < t.length ? t[from][2] : 0; o.end = i ? t[i - 1][3] : 0; o.src = k; o.d = 1
        for (const x of [o.a, o.b, o.c].concat(o.v && typeof o.v === "object" ? kind === "obj" ? o.v.map(e => e[1]) : o.v : [])) if (x && x.d >= o.d) o.d = x.d + 1
        if (o.d > MOST.deep) no("it is nested too deep")
        o[MADE] = true; return o
    }
    function close(s) { if (eat(s)) return true; if (i < t.length) return false; if (k.open === 1 && !k.last) { k.open = 0; k.mended = true; return true } no("it ends in the middle") }     // the last bracket was forgotten
    function items(end) {
        const v = []
        while (!close(end)) {
            v.push(all())
            if (is(":")) no("things go by their place, without names: Stat(\"Down\", n.down)")
            if (eat(",")) { if (is(end)) k.mended = true } else if (!close(end)) no("a , or " + end + " is missing before " + line(k.src.slice(t[i][2], t[i][3]), 20)); else break
        }
        return v
    }
    function one() {
        const from = i, x = t[i]; if (!x) unexpected()
        i++
        if (x[0] === "s") return node("lit", from, { v: x[1] })
        if (x[0] === "n") return Number.isFinite(x[1]) ? node("lit", from, { v: x[1] }) : no("that number is too large")
        if (x[0] === "(") { const v = all(); if (!close(")")) no("a ) is missing"); return v }
        if (x[0] === "[") { const v = items("]"); return node("arr", from, { v }) }
        if (x[0] === "{") {
            const v = []
            while (!close("}")) {
                const key = t[i]; if (!is("w") && !is("s")) unexpected()
                i++; if (key[1] in {}) no("choose another name than " + key[1])
                if (!eat(":")) no("a : is missing after " + line(key[1], 40))
                v.push([key[1], all()])
                if (eat(",")) { if (is("}")) k.mended = true } else if (!close("}")) no("a , or } is missing"); else break
            }
            return node("obj", from, { v })
        }
        if (x[0] === "-") { if (++deep > MOST.deep) no("it is nested too deep"); const a = one(); deep--; return a.k === "lit" && typeof a.v === "number" ? node("lit", from, { v: -a.v }) : node("neg", from, { a }) }
        if (x[0] === "@") {
            const n = t[i]; if (!is("w")) unexpected()
            i++; if (!eat("(")) no("@" + n[1] + " needs its rows in brackets")
            return node("fn", from, { n: "@" + n[1], v: items(")") })
        }
        if (x[0] !== "w") { i--; unexpected() }
        if (eat("(")) {
            const v = items(")"); let n = x[1]
            if (is(".")) no(n === "Source" ? "a Source stands on a line of its own: n = Source(\"net\", {}, 1)" : "nothing can follow " + n + "(...)")
            if (n === "Metric") { n = "Stat"; k.mended = true }
            if (n === "Toggle") {                    // a switch is a choice of two
                n = "Choice"; k.mended = true
                const lit = v => node("lit", from, { v }), s = v[1], on = !s || s.k === "lit" ? s && (s.v === true ? lit("On") : s.v === false ? lit("Off") : s) : node("pick", from, { c: s, a: lit("On"), b: lit("Off") })
                v.splice(1, 1, ...[node("arr", from, { v: [lit("On"), lit("Off")] })].concat(on ? [on] : []))
            }
            return node("call", from, { n, v })
        }
        if (x[1] === "true" || x[1] === "false") return node("lit", from, { v: x[1] === "true" })
        if (x[1] === "null") return node("lit", from, { v: null })
        const path = []
        while (eat(".")) { if (!is("w")) unexpected(); path.push(t[i++][1]) }
        if (is("[")) no("nothing can be picked out with [ ]")
        return node("ref", from, { n: x[1], path })
    }
    function level(n) {
        if (n === LEVEL.length) return one()
        const from = i
        if (n === 2 && (is("!") || is("w") && t[i][1] === "not")) { if (is("!")) k.mended = true; i++; if (++deep > MOST.deep) no("it is nested too deep"); const a = level(2); deep--; return node("not", from, { a }) }
        for (let a = level(n + 1);;) {
            const s = t[i] && (t[i][0] === "w" ? t[i][1] : SAME[t[i][0]] || t[i][0]); if (!s || !LEVEL[n].includes(s)) return a
            if (s !== t[i][1]) k.mended = true
            i++; const b = level(n + 1); a = node("op", from, { op: s, a, b })
        }
    }
    function all() {
        if (++deep > MOST.deep) no("it is nested too deep")
        const from = i, c = level(0)
        if (!eat("?")) { deep--; return c }
        const a = all(); if (!eat(":")) no("a : is missing after ?")
        const b = all(); deep--; return node("pick", from, { c, a, b })
    }
    if (k.bad) no(k.bad)
    const v = all(); if (i < t.length) unexpected()
    return v
}

// A node as text again, for lines that were mended
function print(e, low) {
    const s = x => print(x, 0), rank = e.k === "pick" ? 1 : e.k === "op" ? 2 + LEVEL.findIndex(l => l.includes(e.op)) : e.k === "not" ? 4 : 9
    const t = e.k === "lit" ? JSON.stringify(e.v) : e.k === "arr" ? "[" + e.v.map(s).join(", ") + "]" : e.k === "obj" ? "{" + e.v.map(x => (/^[A-Za-z_]\w*$/.test(x[0]) ? x[0] : JSON.stringify(x[0])) + ": " + s(x[1])).join(", ") + "}"
        : e.k === "ref" ? [e.n].concat(e.path).join(".") : e.k === "neg" ? "-" + print(e.a, 9) : e.k === "not" ? "not " + print(e.a, 4) : e.k === "pick" ? print(e.c, 2) + " ? " + s(e.a) + " : " + s(e.b)
        : e.k === "op" ? print(e.a, rank) + " " + e.op + " " + print(e.b, rank + 1) : e.n + "(" + e.v.map(s).join(", ") + ")"
    return rank < (low || 0) ? "(" + t + ")" : t
}
const wrote = e => e.src.src.slice(e.at, e.end).replace(/\s+/g, " ")

// ---- the check ----------------------------------------------------------------------------------------------------------------
// Every value has a type: k its kind, u its unit, where it comes from (read: a source; by: controls and Keeps of these names; neither: only
// written), half (one of two results is only written), out (words from outside may be in it), fix (its value, if it is only written), of (the
// source field it shows), f (fields or columns)
const NONE = { k: "none", by: [] }                 // something in it is wrong or not there yet, which is said at its place
const KIND = { text: "text", number: "a number", time: "a time", test: "a test", rows: "rows", row: "a row", list: "a list", object: "an object", source: "a source", file: "a file", folder: "a folder", place: "a place", site: "a site", process: "a process", point: "a point", any: "a value known only when read", part: "a part", action: "an action", timer: "a timer", hours: "working hours", keep: "a Keep" }
const FIELD = { text: "text", number: "number", money: "number", date: "time", time: "time", minutes: "number", file: "file", folder: "folder", place: "place", site: "site" }
const EMPTY = { text: "Type something", number: "Type a number", money: "Type an amount", date: "Type a date", time: "Type a time", minutes: "Type how many minutes", file: "Choose a file", folder: "Choose a folder", place: "Type a place", site: "Type a site" }
const WRITTEN = /(^|[^\w.])[$€£¥₹]\s?\d|\d[\d,.]{0,20}\s?([%°$€£¥₹]|(us )?dollars?\b|euros?\b|usd\b|eur\b|gbp\b|k[mg]\b|(kilo|mega|giga|tera)?(bit|byte)s?\b|percent|degrees?\b|miles?\b|[kmgt]?bi?ts?\b|[kmgt]?bi?t\/s|[kmgt]?i?b(ytes?)?(\/s)?\b|[kmg]?bps\b|[mk]?wh?\b|[kmg]?hz\b|rpm\b|ms\b|mph\b|km\/h|volts?\b)/i       // a number with a unit
const SPAN = /\d[\d,.]{0,20}\s?(min|minutes?|h|hrs?|hours?|days?)\b/i, loosely = t => WRITTEN.test(t) || SPAN.test(t.replace(/\b(every|last|past|next|first)\s\d+\s?\w+/gi, " "))       // in a sentence also a length of time, but "every 5 minutes" is no figure
const CLOCK = /^([01]?\d|2[0-3]):[0-5]\d$/, DAY = /^(\d{4})-(\d\d)-(\d\d)(?: (\d\d):(\d\d))?$/
const HOST = /^https:\/\/((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:[a-z]{2,24}|xn--[a-z0-9-]+))(?=[\/?#]|$)/i, INSIDE = /\.(local|localdomain|localhost|internal|intranet|private|lan|home|corp|arpa|onion|ts\.net)$/i
const SECRET = /pass\s?(word|code|phrase|key)|pass(wort|wd)|kennwort|contrasen|mot de passe|\bpins?\b|\bcv[vc]2?\b|\b(card|account|routing) ?(number|no)\b|social security|\bssn\b|\b(one.?time|security|verification|login|log.?in|sign.?in|access|recovery|backup|secret|private|sms|text|2fa|auth\w*|confirmation|\d.?digit|bank|card|api) ?(code|key|phrase|token|word)s?\b|\b(log|sign).?in\b|\b(12|24|twelve|seed) words\b|\bunlock.{0,30}\b(word|code|key|with)\b|\b(word|what|code)\b.{0,30}\bunlock|\bnumber on (your|the) .{0,12}card\b|maiden name|\b(senha|pwd|sudo)\b|парол|код (доступа|подтверждения)|密码|密碼|口令|パスワード|暗号|暗証|비밀번호|암호|كلمة (السر|المرور)|^\W*((your|the|enter|type|a|6|six|digit) ?)*(codes?|tokens?|seed|clave|verification)\W*$/i
const ALIKE = { "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0455": "s", "\u0501": "d", "\u03bf": "o", "\u03b1": "a", "\u03c1": "p", "\u03b9": "i", "\u03bd": "v", "\u0131": "i", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s" }
function secret(t) {
    const s = line(t, 2000).toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").normalize("NFC"), alike = s.replace(/[^a-z\s]/g, c => ALIKE[c] || c), near = alike.replace(/[^a-z]/g, "")
    return SECRET.test(s) || SECRET.test(alike) || /password|passcode|passphrase/.test(near) || /^(your|enter|the)?(pin|pincode|cvv)$/.test(near)
}
const DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
const isTime = t => typeof t === "string" && (CLOCK.test(t) || DAY.test(t) && (d => d[2] >= 1 && d[2] <= 12 && d[3] >= 1 && d[3] <= DAYS[d[2] - 1] && (d[4] || 0) < 24 && (d[5] || 0) < 60)(DAY.exec(t)))
const isPath = t => typeof t === "string" && /^(~|\/)/.test(t) && t.length < 1000 && !/(^|\/)\.|[\u0000-\u001f]|^~[^\/]/.test(t)
const isSite = t => typeof t === "string" && t.length < 254 && /^(router|internet|[a-z0-9-]+(\.[a-z0-9-]+)+)$/i.test(t)
const joined = (a, b) => a.concat(b.filter(x => !a.includes(x)))
const written = t => !t.read && !t.by.length

// A field of a table line as a type: `use:%` is a number of a source, with that unit
function gives(d, of) {
    const t = { k: d.is, u: d.unit || "", read: true, by: [], out: d.is === "text", of }
    if (d.is === "rows") { t.open = !!d.open; t.f = map(); for (const c in d.of) t.f[c] = gives(d.of[c]) }
    return t
}
// What + - * / makes of two units. Together: 1.2 GB times 3; percent of something is of that kind; two different ones leave a bare number
// Whoever times or divides by such a written number wants another unit: `m.free / 1000000000` is no longer in bytes, `minutes / 60` not in minutes.
// Then it stands without one, as "22 bytes" for 22 GB would be a false figure
const turned = (u, by) => { const n = by < 1 ? Math.round(1 / by) : by; return typeof by === "number" && (/^byte|^bit/.test(u) ? n === 8 || n >= 1000 : u === "min" ? /^(60|1440|3600|10080)$/.test(n) : u === "%" ? n === 100 : u !== "$" && u !== "") }
const unit = (op, a, b) => a === "?" || b === "?" ? "" : op === "/" ? a === b ? "" : b === "" || b === "%" ? a : "" : !a || a === "%" && b ? b : !b || b === "%" ? a : ""

function read(text, T, open) {
    const p = { title: "", root: "", text: "", order: [], parts: map(), sources: map(), controls: map(), keeps: map(), alerts: [], page: "", scripts: map(), goes: map(), faults: [], cut: false, open: !!open, T, st: map(), looks: [], long: [] }
    const src = apart(text), where = map(), broken = map(), types = map(), busy = map(), placed = map(), from = map(), said = [], count = { n: 0 }
    let at = "root", deep = 0, height = 0; const heights = map()      // how deep a name goes, through all the names below it: working it out later goes as deep
    const fault = (n, w) => { if (p.faults.length < MOST.faults && !p.faults.some(f => f[0] === n && f[1] === w)) p.faults.push([n, w, where[n] || 1]); return NONE }
    p.page = src.page; p.scripts = src.scripts; p.text = String(text)

    let letters = src.items.reduce((n, k) => n + k.raw.length + 1, 0); for (const s in src.scripts) letters += src.scripts[s].length
    if (letters > MOST.letters) { fault("root", "the piece is longer than 32,000 letters"); src.items = [] }
    else if (src.page.length > MOST.page) { fault("root", "the page is larger than 512 KB"); src.items = [] }
    else if (src.items.filter(k => k.name).length > MOST.lines) { fault("root", "the piece has more than 300 lines"); src.items = [] }
    for (const k of src.items) {
        if (!k.name) { if (k.wrong && !(open && k === src.items[src.items.length - 1])) { where["line " + k.line] = k.line; fault("line " + k.line, "a line has to be name = something") } continue }
        const n = k.name
        if (open && (k.cut && k.last || k.open > 0 && k.tail)) { if (!p.st[n]) broken[n] = true; continue }       // still being written
        const again = n === "root" && where.root; where[n] = k.line; delete p.st[n]; delete broken[n]
        try {
            if (again) throw { say: "there are two roots, and a piece has one" }        // the title comes from the one, the parts from the other
            if (n in {}) throw { say: "choose another name than " + n }
            if (k.cut) { p.cut = true; throw { say: k.bad || "it is cut off in the middle" } }
            const e = parse(k, count); if (!(e.k === "lit" && e.v === null)) p.st[n] = e
        } catch (e) { broken[n] = true; fault(n, e.say || "it can not be read") }
    }
    if (src.items.length) p.text = src.items.map(k => k.name && k.mended && p.st[k.name] && p.st[k.name].src === k ? k.name + " = " + print(p.st[k.name]) : k.raw).join("\n") + src.rest

    // The type of what a name stands for, worked out once
    function named(n) {
        if (types[n]) { height = Math.max(height, heights[n] || 0); return types[n] }
        if (!p.st[n]) return broken[n] || open ? NONE : fault(at, n === "row" ? "row stands only in the press of a Table" : n + " is not written anywhere")
        if (busy[n]) return fault(at, n + " leads back to itself")
        const was = at, high = height; busy[n] = true; at = n; height = 0
        const t = type(p.st[n], null, n); at = was; busy[n] = false; heights[n] = height; height = Math.max(high, height)
        return types[n] = types[n] || t
    }
    const has = f => Object.keys(f).join(", ")
    function type(e, row, name) {
        if (deep >= MOST.deep) return fault(at, "it is nested too deep")
        const high = height; height = 0; deep++; const t = typed(e, row, name); deep--; height = Math.max(high, height + 1)
        return height > MOST.deep ? fault(at, "it is nested too deep") : t
    }
    function typed(e, row, name) {
        const bad = w => fault(at, w)
        if (e.k === "lit") return e.v === null ? bad("null only takes a line away") : { k: { string: "text", number: "number", boolean: "test" }[typeof e.v], u: "", by: [], fix: e.v }
        if (e.k === "arr") return lists(e, row)
        if (e.k === "obj") { const f = map(); for (const x of e.v) f[x[0]] = type(x[1], row); return { k: "object", f, by: [] } }
        if (e.k === "ref") {
            let t = row && e.n === "row" ? row : named(e.n)
            for (let i = 0; i < e.path.length; i++) {
                const x = e.path[i]; if (t.k === "none") return NONE
                const f = t.f && t.k !== "rows" && t.f[x]
                if (!f && t.open && t.k === "row") { t = { k: "any", u: "?", read: true, out: true, by: [] }; continue }
                if (!f) return bad(t.k === "rows" ? `${[e.n].concat(e.path.slice(0, i)).join(".")} is a list of rows: show it in a Table, or add it up with @Sum(${[e.n].concat(e.path.slice(0, i)).join(".")}, "${x}")` : e.n + " has no " + x + (t.f ? ", it has " + has(t.f) : ""))
                t = f
            }
            return t
        }
        if (e.k === "neg") { const a = number(type(e.a, row)); return a.k === "none" ? a : like(a, { fix: a.fix === undefined ? undefined : -a.fix }) }
        if (e.k === "not") { const a = type(e.a, row); return a.k === "none" ? a : a.k !== "test" ? bad("not needs a test") : like(a, { fix: a.fix === undefined ? undefined : !a.fix, of: undefined }) }
        if (e.k === "pick") {
            const c = type(e.c, row), a = type(e.a, row), b = type(e.b, row)
            if (c.k === "none" || a.k === "none" || b.k === "none") return NONE
            if (c.k !== "test") return bad("before ? stands a test, such as w.rain < 40")
            if (a.k !== b.k && a.k !== "any" && b.k !== "any" || /rows|source|action|part|list|object/.test(a.k)) return bad("the two results of ? have to be of one kind")
            return { k: a.k === "any" ? b.k : a.k, u: a.u === b.u ? a.u : "", read: a.read || b.read || c.read, by: joined(joined(c.by, a.by), b.by), out: a.out || b.out, half: written(a) || written(b) || a.half || b.half, f: a.f }
        }
        if (e.k === "op") return sum(e, type(e.a, row), type(e.b, row))
        if (e.k === "fn") return adds(e, row)
        const at0 = name && p.st[name] === e
        if (e.n === "Source") return at0 ? source(name, e) : bad("a Source stands on a line of its own: n = Source(\"net\", {}, 1)")
        if (e.n === "Keep") return at0 ? keep(name, e) : bad("a Keep stands on a line of its own: k = Keep({cups: \"number\"})")
        if (e.n === "Do") return { k: "action", by: [] }
        if (!own(T.parts, e.n)) return bad(`there is no part ${e.n}. The parts are ${has(T.parts)}`)
        return at0 ? part(name, e) : bad(e.n + " is a part: it stands on a line of its own")
    }
    function like(t, o) { return Object.assign({}, t, o) }
    function number(t) { return t.k === "none" || t.k === "number" || t.k === "any" ? t : fault(at, "only numbers can be worked with, this is " + KIND[t.k]) }

    function sum(e, a, b) {
        const bad = w => fault(at, w), op = e.op
        if (a.k === "none" || b.k === "none") return NONE
        const o = { k: "test", u: "", read: a.read || b.read, by: joined(a.by, b.by), out: a.out || b.out, half: a.half || b.half }
        if (op === "and" || op === "or") {
            if (a.k !== "test" || b.k !== "test") return bad(op + " needs two tests")
            return written(a) || written(b) ? bad(`${op} needs two tests of something that is read or yours`) : o
        }
        const test = /[<>=]/.test(op)
        if (test && (a.k === "time" && isTime(b.fix) || b.k === "time" && isTime(a.fix))) return o
        if (test ? !(a.k === b.k && /number|time|test|text/.test(a.k) || a.k === "any" && /any|number|text|test/.test(b.k) || b.k === "any" && /number|text|test/.test(a.k)) || op !== "==" && op !== "!=" && /test|text/.test(a.k + b.k)
            : !(/number|any/.test(a.k) && /number|any/.test(b.k) || a.k === "time" && (b.k === "number" && /[+-]/.test(op) || b.k === "time" && op === "-") || b.k === "time" && a.k === "number" && op === "+"))
            return bad(`${wrote(e.a)} is ${KIND[a.k]} and ${wrote(e.b)} is ${KIND[b.k]}: ${op} does not go with them`)
        const time = a.k === "time" ? b.k === "time" ? "min" : "time" : b.k === "time" ? "time" : ""
        if (/[+\-<>=]/.test(op) && !time && a.u && b.u && a.u !== "?" && b.u !== "?" && a.u !== b.u) return bad(`${a.u} and ${b.u} do not go together`)
        if (test && (bare(a, b) || bare(b, a))) return bad(bare(a, b) || bare(b, a))
        if (a.fix !== undefined && b.fix !== undefined) { o.fix = work(op, a.fix, b.fix); if (typeof o.fix === "object") return bad("it divides by 0") }
        if (test) return o
        if (/[+-]/.test(op) && (written(a) && b.read || written(b) && a.read)) return bad("a written number may not be added to a reading or taken from it")
        if (/[*\/]/.test(op) && (a.fix === 0 || b.fix === 0) && !written(o)) return bad(op === "/" && b.fix === 0 ? "it divides by 0" : "times 0 leaves nothing of the figure")
        e.time = time; e.first = a.k === "time"; o.k = time === "time" ? "time" : "number"; o.out = false
        o.u = time ? time === "min" ? "min" : "" : /[*\/]/.test(op) ? written(b) && turned(a.u, b.fix) || op === "*" && written(a) && turned(b.u, a.fix) ? "" : unit(op, a.u, b.u) : a.u === "?" || b.u === "?" ? "" : a.u || b.u
        if (/[*\/]/.test(op)) o.of = written(a) ? b.of : written(b) ? a.of : undefined
        return o
    }
    // 25 against bits is 25 bits, and what is said of it is never true or always
    function bare(x, n) { return /^(byte|bit\/s)$/.test(x.u) && written(n) && n.fix > 0 && n.fix < 1000 && (x.u === "byte" ? "a size is counted in bytes: 50 GB is written 50000000000" : "a speed is counted in bits: 25 Mbit/s is written 25000000") }
    // Rows of her own, or a plain list
    function lists(e, row) {
        const of = e.v.map(x => type(x, row)); if (of.some(t => t.k === "none")) return NONE
        if (!of.length || of.some(t => t.k !== "object")) return { k: "list", of, by: [], fix: of.length && of.every(t => t.fix !== undefined) ? of.map(t => t.fix) : of.length ? undefined : [] }
        const f = map()
        for (const o of of) for (const c in o.f) {
            const a = f[c], b = o.f[c], figure = written(b) && (b.k === "number" || WRITTEN.test(b.fix))
            if (!/^(text|number|time|test|file|process|point|any)$/.test(b.k)) return fault(at, `${c} has to be a text or a number`)
            f[c] = !a ? like(b, { fix: undefined, of: undefined, figure }) : { k: a.k === b.k ? a.k : "any", u: a.u === b.u ? a.u : "", read: a.read || b.read, by: joined(a.by, b.by), out: a.out || b.out, half: a.half || b.half || written(a) !== written(b), figure: a.figure || figure }
        }
        let by = []; for (const c in f) by = joined(by, f[c].by)
        return { k: "rows", f, by, read: Object.keys(f).some(c => f[c].read), hers: true }
    }
    // @Sum and its like
    function adds(e, row) {
        const bad = w => fault(at, w), t = e.v.map(x => type(x, row)), r = t[0], n = e.n
        if (!/^@(Sum|Avg|Min|Max|First|Last|Count|Today|Round)$/.test(n)) return bad(`there is no ${n}, there are @Sum @Avg @Min @Max @First @Last @Count @Today @Round`)
        if (!r) return bad(n + (n === "@Round" ? " needs a number" : " needs rows"))
        if (t.some(x => x.k === "none")) return NONE
        if (n === "@Round") e.places = t[1] ? t[1].fix : 0
        if (n === "@Round") return t[1] && !(t[1].fix >= 0 && t[1].fix <= 6) ? bad("@Round takes a number and how many places, 0 to 6") : r.fix !== undefined ? like(r, { fix: undefined }) : number(r)
        if (r.k !== "rows") return bad(n + " needs rows, such as p.rows")
        e.f = r.f
        if (n === "@Count") return { k: "number", u: "", read: r.read, by: r.by, half: false }
        const c = t[1] ? t[1].fix : n === "@Today" && r.f.when ? "when" : undefined
        if (typeof c !== "string") return bad(`${n} needs the name of a column: ${n}(${wrote(e.v[0])}, "${Object.keys(r.f)[0] || "price"}")`)
        const f = r.f[c] || (r.open ? { k: "any", u: "?", read: true, out: true, by: [] } : null)
        if (!f) return bad(`${wrote(e.v[0])} have no ${c}, they have ${has(r.f)}`)
        e.c = c
        if (n === "@Today") return /time|any/.test(f.k) ? r : bad(`${c} is ${KIND[f.k]}, @Today needs a time`)
        const one = /First|Last/.test(n); if (!one && !(/number|any/.test(f.k) || f.k === "time" && /Min|Max/.test(n))) return bad(`${c} is ${KIND[f.k]}, ${n} needs numbers`)
        return like(f, { k: f.k === "any" && !one ? "number" : f.k, of: undefined })
    }

    function source(n, e) {
        const bad = w => fault(n, w), name = e.v[0] && e.v[0].k === "lit" ? e.v[0].v : "", s = typeof name === "string" && own(T.sources, name)
        if (!s) return bad(`there is no source ${line(name, 40)}. The sources are ${has(T.sources)}`)
        const o = e.v[1], sec = e.v[2]
        if (o && o.k !== "obj" || e.v.length > 3 || sec && !(sec.k === "lit" && sec.v > 0)) return bad(`a Source is written Source("${name}", {${Object.keys(s.args).filter(a => !s.args[a].may).join(": , ")}${Object.keys(s.args).some(a => !s.args[a].may) ? ": " : ""}}, ${s.every || 10})`)
        const args = map(); let ok = true; const no = w => { ok = false; bad(w) }
        for (const x of o ? o.v : []) {
            const w = s.args[x[0]], t = w ? type(x[1]) : NONE
            if (!w) no(Object.keys(s.args).length ? `${name} takes no ${x[0]}, it takes ${has(s.args)}` : `${name} takes nothing: Source("${name}", {})`)
            else if (t.k === "none") ok = false
            else if (t.read || t.out) no(`${x[0]} may not come from something read: only what you write or the person chooses`)
            else { const why = fits(x[1], t, w.is); if (why) no(`${x[0]} ${why}`) }
            args[x[0]] = x[1]
        }
        for (const a in s.args) if (!s.args[a].may && !args[a]) no(`${name} needs ${a}`)
        if (name === "own" && ok && !own(src.scripts, args.name.v)) { if (open) return NONE; no(`there is no script --- ${line(args.name.v, 40)} below the lines`) }
        if (!ok) return NONE
        if (name === "web") for (const f of args.address.fill || p.st[args.address.n].fill) p.goes[f] = HOST.exec(type(args.address).fix)[1]
        p.sources[n] = { source: name, args, every: s.every && Math.min(86400, Math.max(s.every, sec ? sec.v : 0)) }
        const f = map(); for (const g in s.gives) { f[g] = gives(s.gives[g], { source: n, field: g }); if (s.gives.rows && s.gives.rows.open && f[g].k === "number") f[g].u = "?" }       // nobody knows the unit of a number from a page
        return { k: "source", f, read: true, by: [] }
    }
    function keep(n, e) {
        const f = map(), cols = p.keeps[n] = map(); f.when = { k: "time", u: "", by: [n] }; cols.when = "time"
        if (!e.v[0] || e.v[0].k !== "obj" || !e.v[0].v.length) return fault(n, "a Keep names its columns and their kinds: Keep({cups: \"number\"})")
        for (const x of e.v[0].v) {
            const w = x[1].k === "lit" && x[1].v
            if (x[0] === "when") return fault(n, "the column when is there by itself")
            if (!/^(text|number|money|time)$/.test(w)) return fault(n, `${x[0]} has to be "text", "number", "money" or "time"`)
            if (secret(x[0])) return fault(n, "a piece never asks for passwords, codes or card numbers")
            cols[x[0]] = w; f[x[0]] = { k: w === "money" ? "number" : w, u: w === "money" ? "$" : "", by: [n], out: w === "text" }
        }
        return { k: "keep", is: "Keep", by: [n], f: Object.assign(map(), { rows: { k: "rows", f, by: [n], kept: true }, count: { k: "number", u: "", by: [n] } }) }
    }

    // Whether a value may stand where the table asks for `w`: "" or why not. told: an order that a source or the person has to have named the file for
    function fits(x, t, w, told) {
        const it = wrote(x), a = v => `has to be ${v}, ${line(it, 60)} is ${t.fix !== undefined ? "written" : KIND[t.k]}`
        if (w !== "point" && (t.k === "point" || /^(rows|row|object)$/.test(t.k) && t.f && Object.values(t.f).some(f => f.k === "point"))) return "holds a point, which can only be drawn or opened in the world"
        if (w === "camera") return typeof t.fix === "string" && line(t.fix) ? "" : "has to be written, a part of the name of a camera"
        if (Array.isArray(w)) { const c = isRef(x) && p.controls[x.n]; return w.includes(t.fix) || c && c.options && c.options.every(o => w.includes(o)) ? "" : "has to be one of " + w.map(o => `"${o}"`).join(", ") }
        const kind = {
            text: "text any number", number: "number any", time: "time", folder: "folder", file: "file", place: "place", site: "site", process: "process", point: "point", rows: "rows", row: "row", object: "object", any: "text number time test rows file any place site folder"
        }[w]
        if (kind && kind.split(" ").includes(t.k)) return ""
        if (w === "files") return t.k === "file" && t.fix === undefined || t.k === "rows" && t.f.file && t.f.file.k === "file" ? "" : a("files from the source files, or a file the person chooses")
        if (w === "Timer" || w === "List" || w === "Keep") return isRef(x) && t.is === w ? "" : `has to be the name of a ${w}`
        if (w === "written") return typeof t.fix === "string" && t.fix.trim() ? "" : "has to be written out by you"
        if (w === "list") return Array.isArray(t.fix) && t.fix.length && t.fix.every(o => typeof o === "string" && o) ? "" : "has to be a list of written names"
        if (w === "address" || w === "link") return address(x, t)
        if (w === "time") return isTime(t.fix) ? "" : "is written \"17:00\", \"2027-06-05\" or \"2027-06-05 17:00\""
        if (w === "folder" || w === "file") return isPath(t.fix) ? told ? "has to come from the source files or from the person's own choice" : "" : typeof t.fix === "string" ? /\/\./.test(t.fix) ? "may not hold a name with a dot in front" : `is written "~/${w === "file" ? "Documents/list.csv" : "Downloads"}"` : a(KIND[w])
        if (w === "place") return typeof t.fix === "string" && t.fix.trim() ? "" : a("a place")
        if (w === "site") return isSite(t.fix) ? "" : "has to be \"router\", \"internet\", a name such as \"example.org\", or a Field of the kind site"
        return a(KIND[w] || w)
    }
    // Whether a control begins with something read, or kept, which may have been read: then what is in it was not typed by anybody
    const led = v => !!v.read || (v.by || []).some(n => p.keeps[n] || types[n] && types[n].led)
    // An address is written out. After the host {q} may stand, where q is typed or chosen by the person, never read
    function address(x, t) {
        const s = t.fix, h = typeof s === "string" && HOST.exec(s)
        if (typeof s !== "string") return "has to be written out, nothing read may be an address"
        if (!h) return /^https:\/\/[^\/?#]*@/i.test(s) ? "may not hold a user name" : /^https:\/\/[^\/?#]*\{/i.test(s) ? "has to name its host in full" : "has to begin with https:// and a public host, without a port"
        if (INSIDE.test(h[1])) return "may not lead into this computer or this network"
        if (s.length > 2000 || /[^\x21-\x7e]|["'<>\\^`|]/.test(s)) return "holds a mark that no address has"
        const fill = []
        for (const b of s.slice(h[0].length).match(/\{[^}]*\}?|\}/g) || []) {
            const n = b.slice(1, -1), c = /^\{[A-Za-z_]\w*\}$/.test(b) && named(n) && p.controls[n]
            if (!c && open && /^\{\w+\}$/.test(b) && !p.st[n]) return "waits"
            if (!c || !(c.part === "Choice" || c.part === "Field" && /^(text|number|date|time|minutes)$/.test(c.kind)) || types[n].out || types[n].led) return `can only be filled in from a Choice or a Field of text, number, date, time or minutes, not from ${line(b, 40)}`
            fill.push(n)
        }
        x.fill = fill; return ""
    }

    // What a part does: the name and arguments of Do(...), each argument with its type
    function action(x, row) {
        let d = x; for (let i = 0; i < 9 && isRef(d) && p.st[d.n]; i++) d = p.st[d.n]
        const bad = w => { fault(at, w); return null }
        if (isRef(d) && (open || broken[d.n])) return null
        if (d.k !== "call" || d.n !== "Do") return bad("what it does is written Do(\"copy\", {value: total})")
        const name = d.v[0] && d.v[0].k === "lit" ? d.v[0].v : "", a = typeof name === "string" && own(T.actions, name), g = d.v[1]
        if (!a) return bad(`there is no action ${line(name, 40)}. The actions are ${has(T.actions)}`)
        if (g && g.k !== "obj" || d.v.length > 2) return bad(`it is written Do("${name}", {${Object.keys(a.args).map(k => k + ": …").join(", ")}})`)
        const out = { name, kind: a.kind, args: map(), by: [] }; let ok = true
        for (const y of g ? g.v : []) {
            const w = a.args[y[0]], t = w ? type(y[1], row) : NONE
            if (!w) { ok = false; bad(`${name} takes no ${y[0]}` + (Object.keys(a.args).length ? `, it takes ${has(a.args)}` : "")); continue }
            if (t.k === "none") { ok = false; continue }
            let why = fits(y[1], t, w.is, a.kind === "told")
            // Words from outside may be copied, put into a list or a Keep, or name a new file. Nowhere else: they could be an order
            if (!why && w.is === "text" && (t.out || t.read) && name !== "list.add" && !(a.kind === "told" && y[0] === "name")) why = "may not come from something read"
            if (!why && w.is === "object") why = holds(y[1], t, g)
            if (why === "waits") ok = false; else if (why) { ok = false; bad(y[0] + " " + why) }
            out.args[y[0]] = { e: y[1], t, is: w.is }; out.by = joined(joined(out.by, t.by || []), y[1].fill || [])
        }
        for (const k in a.args) if (!a.args[k].may && !out.args[k] && !(g && g.v.some(y => y[0] === k))) { ok = false; bad(`${name} needs ${k}`) }
        return ok ? out : null
    }
    // A new row has to fit the Keep that it goes into
    function holds(x, t, g) {
        const k = g.v.find(y => y[0] === "keep"), cols = k && isRef(k[1]) && p.keeps[k[1].n]; if (!cols) return ""
        if (x.k !== "obj" || !x.v.length) return "is written {" + Object.keys(cols).filter(c => c !== "when").map(c => c + ": …").join(", ") + "}"
        for (const c in t.f) {
            if (c === "when" || !cols[c]) return `has no ${c}, ${k[1].n} has ${Object.keys(cols).filter(c => c !== "when").join(", ")}`
            if (t.f[c].k === "none") return "waits"
            const w = cols[c] === "money" ? "number" : cols[c], y = x.v.find(y => y[0] === c)[1], why = fits(y, t.f[c], w); if (why) return `: ${c} ${why}`
            if (w === "time") y.moment = true
        }
        return ""
    }

    // Her words with {n.down} in them: each brace as a node of its own
    function words(x, row) {
        if (isRef(x) && p.st[x.n] && /^(lit|pick)$/.test(p.st[x.n].k)) { const t = named(x.n); return t.k === "none" ? t : words(p.st[x.n], row) }
        if (x.k === "pick") { const c = type(x.c, row), a = words(x.a, row), b = words(x.b, row); return c.k === "none" || a.k === "none" || b.k === "none" ? NONE : c.k !== "test" ? fault(at, "before ? stands a test, such as w.rain < 40") : { k: "text", by: joined(c.by, joined(a.by, b.by)), read: true, loose: a.loose || b.loose } }
        if (x.k !== "lit" || typeof x.v !== "string") return showable(type(x, row))
        const o = { k: "text", by: [], loose: loosely(x.v.replace(/\{[^{}]*\}/g, " ").normalize("NFKC")) }; x.fill = []
        for (const b of x.v.match(/\{[^{}]*\}|[^{}]+|[{}]/g) || []) {
            if (b[0] !== "{" || b.length < 2) { x.fill.push(b); continue }
            let e; try { e = parse(lex({ src: "", toks: [], open: 0, last: true }, b.slice(1, -1)), count) } catch (w) { return fault(at, `in ${line(b, 60)}: ${w.say || "it can not be read"}`) }
            const t = showable(type(e, row)); if (t.k === "none") return t
            if (t.half && t.k !== "text") return fault(at, `in ${line(b, 60)} one of the two results is only written`)
            if (written(t) && (t.k === "number" || WRITTEN.test(t.fix)) || t.loose) o.loose = true
            o.by = joined(o.by, t.by); o.read = o.read || t.read; e.t = t; x.fill.push(e)
        }
        said.push([at, x.v]); return o
    }
    function showable(t) { return /^(none|text|number|time|test|any|place|site|file|folder)$/.test(t.k) ? t : fault(at, `${KIND[t.k]} can not stand in a text` + (t.k === "source" ? `, one of its fields can: ${has(t.f)}` : t.k === "rows" ? ", a Table shows it" : "")) }

    // The parts in a list, as names. One written right there gets a name from the list and its own words, so that it stays the same when others come before it
    function kids(n, e, flat) {
        const out = []
        if (e.k !== "arr") { fault(at, "the parts stand in a list: [now, trend]"); return out }
        e.v.forEach((x, i) => {
            const bad = w => fault(at, `number ${i + 1} in its list${w}`)
            let name = isRef(x) ? x.n : ""
            if (x.k === "call" && own(T.parts, x.n)) {
                const w = x.v[0] && x.v[0].k === "lit" ? line(x.v[0].v, 24).replace(/\W+/g, "_") : ""
                name = n + "_" + (w || x.n); for (let j = 2; p.st[name] || name in {}; j++) name = name.replace(/_\d+$/, "") + "_" + j
                p.st[name] = x; from[name] = from[n] || n; where[name] = where[at] || 1
            }
            if (!name) return bad(x.k === "call" ? ` is ${x.n}, which is no part. The parts are ${has(T.parts)}` : " is not a part")
            const loop = busy[name], t = named(name), part = p.parts[name]
            if (loop) return
            if (t.k === "alert") return
            if (!part && !(t.k === "none")) return bad(`, ${name}, is ${KIND[t.k]}, not a part`)
            if (part && /^(Card|Box)$/.test(part.part)) return bad(` is a ${part.part}, which only root can be`)
            if (placed[name]) return bad(`, ${name}, stands in the piece already`)
            placed[name] = true
            if (flat && part && part.part === "Row") { out.push(...part.kids); return }          // a row in a row is one row
            if (!part) p.parts[name] = blank(); out.push(name)
        })
        return out
    }
    function blank() { return { part: "", args: map(), kids: [], mark: "", does: "" } }

    // One part: its arguments as the table has them, then what only this part asks for
    function part(n, e) {
        const P = p.parts[n] = Object.assign(blank(), { node: e, in: from[n] || n }), A = P.args, t = P.t = map(), sig = T.parts[e.n], how = `${e.n}(${sig.map(q => q.name + (q.may ? "?" : "")).join(", ")})`
        let ok = true, by = [], real = false, loose = false, me = null
        const bad = w => { ok = false; fault(at, w) }
        if (e.v.length > sig.length) bad(`${e.n} takes no more than ${how}`)
        sig.forEach((q, i) => { const x = e.v[i]; if (x && !(x.k === "lit" && x.v === null)) A[q.name] = x; else if (!q.may) bad(`${e.n} needs ${q.name}: ${how}`) })
        for (const q of sig) if (A[q.name] && Array.isArray(q.is)) { t[q.name] = type(A[q.name]); if (t[q.name].k === "none") ok = false; else if (!q.is.includes(t[q.name].fix)) bad(`${q.name} has to be one of ${q.is.map(o => `"${o}"`).join(", ")}`) }
        // Names on the card are written out: words from outside could look like ours there
        const label = q => { if (!A[q]) return ""; const v = type(A[q]); if (v.k === "none") { ok = false; return "" } if (typeof v.fix !== "string" || !line(v.fix)) { bad(typeof v.fix !== "string" ? `${q} has to be written out, in quotes` : `${q} needs a word, such as "Router"`); return "" } said.push([n, v.fix]); if (/\{\s*[A-Za-z_][^{}]*\}/.test(v.fix)) bad(`only a Text fills in {...}, ${q} does not`); return line(v.fix, 120) }
        const name = A.label ? label("label") : A.title ? label("title") : ""; P.label = name
        // Something read or something of the person's: the ground under every figure
        const live = (q, kinds, say) => {
            if (!A[q]) return NONE
            const v = t[q] = type(A[q]); if (v.k === "none") { ok = false; return v }
            if (!kinds.includes(v.k)) bad(`${q} has to be ${say}, ${line(wrote(A[q]), 60)} is ${KIND[v.k]}` + (v.k === "source" ? `, it has ${has(v.f)}` : ""))
            else if (written(v)) bad(`${e.n} shows only what is read or what is the person's, and ${line(wrote(A[q]), 60)} is only written`)
            else if (v.half) bad(`in ${q} a result is only written, and nobody has measured it`)
            by = joined(by, v.by); real = real || v.read; return v
        }
        const other = (q, kinds, say) => { if (!A[q]) return NONE; const v = t[q] = type(A[q]); if (v.k === "none") ok = false; else if (!kinds.includes(v.k)) bad(`${q} has to be ${say}, ${line(wrote(A[q]), 60)} is ${KIND[v.k]}`); return v }
        const does = (q, row, free) => {
            if (!A[q]) return
            const d = action(A[q], row); if (!d) { ok = false; return }
            if (free && d.kind !== "free") bad(`${d.name} may not stand in a ${e.n}, it needs a Button`)
            P.action = d; P.does = d.name; P.needs = joined(P.needs || [], d.by)
        }
        const words_ = q => { if (!A[q]) return; const v = t[q] = type(A[q]); if (v.k === "none") ok = false; else if (showable(v).k === "none") ok = false; else if (typeof v.fix === "string") { said.push([n, v.fix]); loose = loose || loosely(v.fix); if (/\{\s*[A-Za-z_][^{}]*\}/.test(v.fix)) bad(`only a Text fills in {...}, ${q} does not`) } else if (written(v) || v.half) loose = loose || v.k === "number" }
        const WHAT = ["number", "text", "time", "test", "any", "place", "site", "file", "folder"]

        if (e.n === "Card") { if (n !== "root") bad("only root is a Card"); else { p.title = name; if (A.parts) P.kids = kids(n, A.parts); if (!open && A.parts && A.parts.k === "arr" && !A.parts.v.length) bad("the card has nothing in it, name its parts in the list") } }
        else if (e.n === "Row") { if (A.parts) P.kids = kids(n, A.parts, true) }
        else if (e.n === "Text") { if (A.words) { const v = t.words = words(A.words); if (v.k === "none") ok = false; loose = !!v.loose; P.needs = v.by; real = true } }
        else if (e.n === "Stat") { live("value", WHAT, "one value"); words_("note") }
        else if (e.n === "State") { live("good", ["test"], "a test, such as r.ok or w.rain < 40"); words_("yes"); words_("no") }
        else if (e.n === "Progress") {
            const v = live("value", ["number", "any"], "a number"), whole = A.of && type(A.of)
            const o = v.u === "%" && whole.fix === 100 ? t.of = whole : live("of", ["number", "any"], "a number")         // 100 is what percent are of, and no figure of hers
            if (ok && v.u && o.u && v.u !== o.u && v.u !== "?" && o.u !== "?") bad(`${v.u} and ${o.u} do not go together`)
        }
        else if (e.n === "Trend") { live("value", ["number", "any"], "a number"); const m = other("minutes", ["number"], "a number"); if (m.k !== "none" && !(m.fix > 0 && m.fix <= 1440)) bad("minutes has to be a written number, 1 to 1440") }
        else if (e.n === "Chart" || e.n === "Table") {
            const r = A.rows ? t.rows = type(A.rows) : NONE; if (r.k === "none") ok = false; else if (r.k !== "rows") bad(`${e.n} needs rows, ${line(wrote(A.rows), 60)} is ${KIND[r.k]}`)
            if (r.k === "rows") {
                P.cols = []
                const f = e.n === "Table" ? A.fields && type(A.fields) : { fix: ["name", "value"].map(q => A[q] ? type(A[q]).fix : "") }
                if (e.n === "Table" && f && f.k === "none") ok = false
                else if (!f || !Array.isArray(f.fix) || !f.fix.length || f.fix.some(c => typeof c !== "string")) bad(`${e.n === "Table" ? "fields are" : "name and value are"} written names of columns: "${Object.keys(r.f).filter(c => r.f[c].k !== "point").slice(0, 3).join("\", \"")}"`)
                else if (f.fix.length > MOST.fields) bad("a Table has at most 8 fields")
                else for (const c of f.fix) { const x = r.f[c] || (r.open ? { k: "any", u: "", read: true, by: [], out: true } : null); if (x && x.k === "point") bad(`${c} is a point, only a Map draws it`); else if (x) P.cols.push({ name: c, t: x }); else bad(`${line(wrote(A.rows), 60)} have no ${line(c, 40)}, they have ${has(r.f)}`) }
                if (e.n === "Chart" && ok && !/number|any/.test(P.cols[1].t.k)) bad(`${P.cols[1].name} is ${KIND[P.cols[1].t.k]}, a Chart draws numbers`)
                by = r.by; real = r.read; loose = !!r.hers && (P.cols.some(c => c.t.figure) || !P.cols.some(c => !written(c.t)))
                P.look = isRef(A.rows) ? "" : A.rows.k === "ref" ? A.rows.n : ""
                if (e.n === "Table") does("press", { k: "row", f: r.f, open: r.open, read: r.read, by: r.by })
                p.long.push(n)
            }
        }
        else if (e.n === "Lines") live("value", ["text", "any"], "text")
        else if (e.n === "Picture") { const v = A.file ? t.file = type(A.file) : NONE, why = v.k === "none" ? "" : fits(A.file, v, "file"); if (v.k === "none") ok = false; if (why) bad("file " + why); P.needs = v.by }
        else if (e.n === "Map") {
            const r = A.rows ? t.rows = type(A.rows) : NONE, f = r.f || {}; P.where = Object.keys(f).find(c => f[c].k === "point")
            if (r.k === "none") ok = false; else if (r.k !== "rows" || !P.where) bad("Map needs rows with a point, such as those of devices and heard")
            by = r.by || []; real = true; P.action = { name: P.does = "world.show", kind: "free", args: {} }; p.long.push(n)
        }
        else if (e.n === "Camera") { real = true; if (A.device) { const v = t.device = type(A.device), why = v.k === "none" ? "" : fits(A.device, v, "camera"); if (v.k === "none") ok = false; if (why) bad("device " + why) } }
        else if (e.n === "Time") { const v = A.value && type(A.value); if (v && isTime(v.fix)) { t.value = v; real = true } else live("value", ["time"], "a time: one that is read, or written \"17:00\" or \"2027-06-05\"") }
        else if (e.n === "Link") { const v = A.to ? type(A.to) : NONE, why = v.k === "none" ? "" : address(A.to, v); if (v.k === "none" || why === "waits") ok = false; else if (why) bad("to " + why); P.needs = A.to && A.to.fill || [] }
        else if (e.n === "Button") does("action")
        else if (e.n === "Field") {
            const kind = t.kind && t.kind.fix; me = { k: FIELD[kind] || "none", u: kind === "money" ? "$" : kind === "minutes" ? "min" : "" }
            if (A.start && ok) { const v = t.start = type(A.start); if (v.k === "none") ok = false; else { const why = fits(A.start, v, me.k); if (why) bad("start " + why); me.out = v.out; me.led = led(v); if (secret(v.fix)) said.push([n, v.fix]) } }
            if (secret(name)) bad("a piece never asks for passwords, codes or card numbers")
            P.kind = kind
        }
        else if (e.n === "Choice") {
            const o = A.options ? type(A.options) : NONE, v = o.fix; P.options = []
            if (A.options && (!Array.isArray(v) || !v.every(x => /string|number/.test(typeof x)))) { if (o.k === "none") ok = false; else bad("options is a written list: [\"Small\", \"Large\"]") }
            else if (A.options && (v.length < 2 || v.length > 50 || v.some((x, i) => v.indexOf(x) !== i))) bad("a Choice has 2 to 50 different options")
            else if (A.options) { P.options = v; v.forEach(x => said.push([n, String(x)])) }
            me = { k: P.options.length && P.options.every(x => typeof x === "number") ? "number" : "text", u: "" }; P.kind = me.k
            const s = other("start", [me.k, "any"], me.k === "number" ? "one of the numbers" : "one of the options"); if (ok && s.fix !== undefined && !P.options.includes(s.fix)) bad(`start has to be one of its options, ${line(s.fix, 40)} is not`)
            me.led = led(s)
        }
        else if (e.n === "Slider") {
            const a = other("from", ["number", "any"], "a number"), b = other("to", ["number", "any"], "a number"), s = other("start", ["number", "any"], "a number")
            if (ok && a.fix !== undefined && b.fix !== undefined && a.fix >= b.fix) bad(a.fix === b.fix ? "its ends are equal, so nothing can be moved" : "from has to be less than to")
            if (ok && s.fix !== undefined && (s.fix < a.fix || s.fix > b.fix)) bad("start has to lie between from and to")
            me = { k: "number", u: [s, a, b].map(x => x.u).find(u => u && u !== "?") || "" }; P.kind = "number"
        }
        else if (e.n === "List") { const s = A.start ? t.start = type(A.start) : { fix: [] }; if (s.k === "none") ok = false; else if (!Array.isArray(s.fix) || !s.fix.every(x => typeof x === "string")) bad("start is a written list: [\"milk\", \"eggs\"]"); me = { k: "rows", f: Object.assign(map(), { words: { k: "text", u: "", by: [n], out: true }, done: { k: "test", u: "", by: [n] } }) }; P.kind = "list"; p.long.push(n) }
        else if (e.n === "Timer") { const m = other("minutes", ["number", "any"], "a number"); if (m.fix !== undefined && !(m.fix > 0 && m.fix <= 14400)) bad("minutes has to be more than 0 and at most 10 days"); if (m.u && !/^(min|\?)$/.test(m.u)) bad(`minutes can not be ${m.u}`); me = { k: "timer" }; P.kind = "timer"; P.needs = m.by }
        else if (e.n === "Hours") { me = { k: "hours" }; P.kind = "hours" }
        else if (e.n === "Alert") {
            const w = label("words"), x = A.value, v = x ? type(x) : NONE, u = other("than", ["number", "text", "test", "time", "any"], "an amount"); delete p.parts[n]
            if (x && v.k !== "none" && !(x.k === "ref" && x.path.length === 1 && v.of && v.of.source === x.n && /^(number|text|test|time)$/.test(v.k))) bad("value has to be one field of a source, such as f.count")
            else if (v.k === "none") ok = false
            else if (u.k !== "none" && (u.read || u.k !== v.k && !(v.k === "time" && isTime(u.fix)))) bad(u.read ? "than has to be written, or something of the person's" : `than has to be ${KIND[v.k]}`)
            else if (bare(v, u)) bad(bare(v, u))
            else if (/text|test/.test(v.k) && t.is && t.is.fix !== "equal") bad(`${wrote(x)} is ${KIND[v.k]}, which can only be "equal"`)
            if (ok) p.alerts.push({ name: n, words: w, source: x.n, field: x.path[0], is: t.is.fix, than: A.than, at: v.k === "time" })
            return ok ? { k: "alert", by: [] } : NONE
        }
        else if (e.n === "Box") {
            if (n !== "root") bad("only root is a Box")
            p.title = name; P.gives = map(); P.acts = map(); P.needs = []
            if (A.gives && A.gives.k !== "obj") bad("gives is written {picture: p.first}")
            else for (const x of A.gives ? A.gives.v : []) { const v = type(x[1]); if (v.k === "none") { ok = ok && open; continue } if (!/^(text|number|time|test|any|file|place|site)$/.test(v.k)) bad(`${x[0]} can not be given: it is ${KIND[v.k]}${v.k === "rows" ? ". A page gets single values and pictures, rows stand in a Card" : ""}`); P.gives[x[0]] = { e: x[1], t: v }; P.needs = joined(P.needs, v.by) }
            if (A.does && A.does.k !== "obj") bad("does is written {save: Do(\"picture.save\", {name: \"Drawing\"})}")
            else for (const x of A.does ? A.does.v : []) { const d = action(x[1]); if (!d) { ok = ok && open; continue } if (d.name === "ask") bad("a page may not speak to Astrid"); P.acts[x[0]] = d; P.needs = joined(P.needs, d.by) }
            if (!p.page.trim() && !open) bad("the page is missing: --- page and then the html")
            else if (!open) {                    // a page that shows nothing of what it is given, or has no button for what it may do, looks right and does nothing
                const html = p.page.replace(/<script[^]*?(<\/script>|$)/gi, ""), has = (what, x) => new RegExp("data-" + what + "\\s*=\\s*[\"']?" + x + "(?!\\w)").test(html), given = Object.keys(P.gives)
                if (given.length && !given.some(x => has("from", x))) bad(`the page shows nothing of ${given.join(", ")}: it needs data-from="${given[0]}"`)
                for (const x in P.acts) if (!has("do", x)) bad(`the page has no button for ${x}: <button data-do="${x}">`)
            }
        }

        if (me && ok) {                          // from here on its name is its value, also in what it does itself
            p.controls[n] = { part: e.n, kind: P.kind, label: name, options: P.options }
            types[n] = Object.assign({ is: e.n, by: [n], out: false }, me)
            if (A.does) does("does", null, true)
        }
        // "Down" may not stand over n.up
        const of = (t.value || t.good || {}).of, f = of && p.sources[of.source] && T.sources[p.sources[of.source].source].gives
        if (f) for (const o in f) if (o !== of.field) {
            const w = name.toLowerCase().split(/[^a-z]+/), as = x => w.some(y => y && y.startsWith(x))
            if (name.toLowerCase() === o || f[o].unit && f[o].unit === f[of.field].unit && as(o) && !as(of.field)) { bad(`it says ${name} and shows ${of.field}`); break }
        }
        loose = loose || /Stat|State|Progress|Trend|Card|Box/.test(e.n) && WRITTEN.test(name)
        P.by = by; P.mark = loose ? "not measured" : !real && by.length ? "from" : ""
        if (ok) P.part = e.n; else if (me) delete types[n]
        return !ok ? NONE : me ? types[n] : { k: "part", by: [] }
    }

    // Root first, and only what it reaches; then what may stand by itself
    const root = p.st.root
    if (!root) { if (!broken.root && !open && !p.faults.length) fault("root", "root is missing: root = Card(\"What it is\", [first, second])") }
    else if (root.k !== "call" || !/^(Card|Box)$/.test(root.n)) fault("root", "root has to be a Card or a Box")
    else {
        named("root"); at = "root"; const P = p.parts.root
        if (P && P.part) p.root = P.part; else if (root.n === "Card" && P && p.title) { P.part = p.root = "Card" }      // one wrong thing in its list leaves the others
        if (p.page && root.n === "Card") fault("root", "a page needs a Box as root")
    }
    p.looks = Object.keys(p.sources)
    for (const n in p.st) if (p.st[n].k === "call" && !types[n] && p.root) {
        if (p.st[n].n === "Alert") named(n)
        else if (own(T.parts, p.st[n].n) && !open) fault(n, "it does not stand in the card, add it to a list")
    }
    const walk = ks => { for (const k of ks) { p.order.push(k); if (p.parts[k].part === "Row") walk(p.parts[k].kids) } }
    if (p.root) walk(p.parts.root.kids)
    // Whoever is asked has to be able to see where: no hidden field, and no place to type below words that ask for a secret
    const asks = Object.keys(p.controls).filter(n => /^(Field|List)$/.test(p.controls[n].part)), hint = asks.length && said.find(x => secret(x[1]))
    if (hint) { fault(hint[0], "a piece never asks for passwords, codes or card numbers"); for (const n of asks.concat(hint[0] === "root" ? [] : [hint[0]])) if (p.parts[n]) p.parts[n].part = "" }
    const hidden = n => !p.order.includes(n) && !!p.controls[n]
    if (!open) for (const n in p.controls) if (hidden(n) && !p.faults.some(f => f[0] === n)) fault(n, "it is used but does not stand in the card, so nobody sees it")
    for (const n in p.parts) {
        const P = p.parts[n]; if (P.by && P.by.concat(P.needs || []).some(hidden) && n !== "root") P.part = ""
        if (P.mark === "from") { const w = P.by.map(b => p.controls[b] ? p.controls[b].label : "what you noted"); P.mark = "from " + (w.length > 3 ? "the fields" : list(w)) }
    }
    return p
}
function check(text, T) { return read(text, T).faults }

// ---- values -------------------------------------------------------------------------------------------------------------------
// A sign that there is no value stands for itself all the way through a sum. Only what `sign` made counts as one, a reading can not look like it
const sign = o => { o[SIGNS] = true; return o }, isSign = v => v !== null && typeof v === "object" && v[SIGNS] === true
const WAIT = sign({ wait: true })
const context = (p, env, row, cols) => ({ env: env || {}, now: Number(own(env, "now")) || 0, row, cols, memo: map(), cut: new Map(), left: MOST.steps, old: 0, at: 0, pace: 0 })

function work(op, a, b) {
    const v = op === "+" ? a + b : op === "-" ? a - b : op === "*" ? a * b : op === "/" ? a / b : op === "<" ? a < b : op === ">" ? a > b : op === "<=" ? a <= b : op === ">=" ? a >= b : op === "==" ? a === b : a !== b
    return typeof v === "number" && !Number.isFinite(v) ? sign({ silent: op === "/" ? "it would divide by 0" : "it is too large" }) : v
}
// A written time as Unix seconds. "17:00" is the next one; next to a time it is the one of today, or no time would ever be past it
function unix(t, now, today) {
    if (!isTime(t)) return null
    const n = new Date(now * 1000), c = CLOCK.test(t) && t.split(":").map(Number), d = !c && DAY.exec(t).slice(1).map(x => Number(x || 0))
    if (d) return new Date(d[0], d[1] - 1, d[2], d[3], d[4]).getTime() / 1000
    const at = k => new Date(n.getFullYear(), n.getMonth(), n.getDate() + k, c[0], c[1]).getTime() / 1000
    return today || at(0) > now ? at(0) : at(1)
}
// What a source or the keeper gave, taken only as the kind that the table names. Anything else is nothing
function as(kind, v) {
    if (kind === "number" || kind === "time") return typeof v === "number" && Number.isFinite(v) ? v : null
    if (kind === "test") return typeof v === "boolean" ? v : null
    if (kind === "any") return typeof v === "string" || typeof v === "boolean" || typeof v === "number" && Number.isFinite(v) ? v : null
    if (kind === "rows") return Array.isArray(v) ? v : null
    if (kind === "point") return Array.isArray(v) && v.length === 3 && Number.isFinite(v[0]) && Number.isFinite(v[1]) && typeof v[2] === "string" ? v : null
    return typeof v === "string" ? v : kind === "text" && typeof v === "number" ? String(v) : null
}
const keyOf = (s, args, typed) => { const flat = o => Object.keys(o).sort().map(k => JSON.stringify(k) + ":" + JSON.stringify(o[k])).join(); return s + "{" + flat(args) + "}" + (Object.keys(typed).length ? "{" + flat(typed) + "}" : "") }

// What a source is asked, or the sign that something for it is missing
function asked(p, n, c) {
    if (c.memo["?" + n]) return c.memo["?" + n]
    const s = p.sources[n]; if (!s) return WAIT
    const a = { source: s.source, args: {}, typed: {}, every: s.every, of: n }, w = p.T.sources[s.source].args; let no = null
    for (const k in s.args) { const v = hand(p, s.args[k], w[k].is, c, a.typed); if (isSign(v)) no = no || v; else a.args[k] = v }
    if (!no) a.key = keyOf(a.source, a.args, a.typed) + (/^(web|serial|own)$/.test(a.source) ? " " + p.title : "")     // their yes and their script belong to one piece
    return c.memo["?" + n] = no || a
}
// An argument as it goes to the keeper
function hand(p, e, is, c, typed) {
    if (is === "Timer" || is === "List" || is === "Keep") { if (is === "Timer") { const m = val(p, p.parts[e.n].args.minutes, c); if (isSign(m)) return m; typed[e.n] = m } return e.n }
    for (const n of (is === "address" || is === "link") && (e.fill || isRef(e) && p.st[e.n].fill) || []) { const v = typedOf(p, n, c); if (isSign(v)) return v; typed[n] = v }
    if (is === "object") { const o = {}; for (const x of e.v) { const v = plain(p, x[1], c); if (isSign(v)) return v; o[x[0]] = x[1].moment && typeof v === "string" ? unix(v, c.now) : v } return o }
    const v = plain(p, e, c); if (isSign(v)) return v
    if (is === "text") return String(v)
    if (is === "time") return typeof v === "string" ? unix(v, c.now) : v
    if (is === "files") return Array.isArray(v) ? v.map(r => as("file", own(r, "file"))).filter(f => f !== null) : [v]
    if (is === "any") return Array.isArray(v) ? v.map(r => Object.keys(r || {}).map(k => cell(own(r, k), "")).join("\t")).join("\n") : say(v, (e.t || {}).u, c.now)
    return v
}
function plain(p, e, c) { const v = val(p, e, c); return v === undefined || v === null ? sign({ silent: "nothing is there" }) : v }

// What a control stands at, as it is written: what was typed, else its start
function typedOf(p, n, c) {
    const P = p.parts[n], k = p.controls[n]; if (!P || !k) return WAIT
    let v = own(own(c.env, "typed"), n); const need = () => sign({ need: k.part === "Choice" ? "Choose: " + k.label : EMPTY[k.kind] })
    const kind = k.kind === "date" || k.kind === "time" ? "date" : FIELD[k.kind] || k.kind, right = v => kind === "date" ? isTime(v) : kind === "list" ? Array.isArray(v) : as(kind, v) !== null && v !== "" && (k.part !== "Choice" || k.options.includes(v))
    if (kind !== "list" && (v === null || v === "")) return need()                             // emptied by hand
    if (v === undefined || !right(v)) {
        if (kind === "list") return (P.t.start ? P.t.start.fix : []).map(w => ({ words: w, done: false }))
        if (!P.args.start) return need()
        if ((v = val(p, P.args.start, c)) === null || isSign(v)) return v || need()
        if (kind === "date" && typeof v === "number") { const d = new Date(v * 1000), two = x => String(x).padStart(2, "0"); v = k.kind === "time" ? two(d.getHours()) + ":" + two(d.getMinutes()) : d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()) }
        if (!right(v)) return need()
    }
    if (k.part === "Slider") { const a = val(p, P.args.from, c), b = val(p, P.args.to, c); if (isSign(a) || isSign(b)) return isSign(a) ? a : b; v = Math.max(a, Math.min(b, v)) }
    return v
}
function start(p, n, env) { const c = context(p, Object.assign({}, env, { typed: {} })), v = typedOf(p, n, c); return isSign(v) ? null : v }

// What a node comes to
function val(p, e, c) {
    if (e.k === "lit") return e.v
    if (e.k === "arr") { const v = e.v.map(x => val(p, x, c)); return v }
    if (e.k === "obj") { const o = map(); for (const x of e.v) o[x[0]] = val(p, x[1], c); return o }
    if (e.k === "neg") { const a = val(p, e.a, c); return isSign(a) ? a : -a }
    if (e.k === "not") { const a = val(p, e.a, c); return isSign(a) ? a : !a }
    if (e.k === "pick") { const t = val(p, e.c, c); return isSign(t) ? t : val(p, t ? e.a : e.b, c) }
    if (e.k === "op") {
        let a = val(p, e.a, c), b = val(p, e.b, c)
        if (e.op === "and" || e.op === "or") { const stop = e.op === "or"; return a === stop || b === stop ? stop : isSign(a) ? a : isSign(b) ? b : !stop }     // rain at 90% is no weather for riding, wind known or not
        if (isSign(a) || isSign(b)) return isSign(a) && !(a === WAIT && isSign(b)) ? a : b
        if (typeof a === "string" && typeof b === "number" && isTime(a)) a = unix(a, c.now, true); else if (typeof b === "string" && typeof a === "number" && isTime(b)) b = unix(b, c.now, true)
        if (/[-+*\/]/.test(e.op) || /[<>]/.test(e.op)) if (typeof a !== "number" || typeof b !== "number") return sign({ silent: "it is not a number" })
        return e.time === "min" ? (a - b) / 60 : e.time === "time" ? work(e.op, e.first ? a : a * 60, e.first ? b * 60 : b) : work(e.op, a, b)
    }
    if (e.k === "fn") return many(p, e, c)
    if (e.k === "call") return null
    if (c.cols && e.n === "row") return e.path.length ? inRow(c.row, e.path[0], c.cols) : c.row
    const s = p.st[e.n]; if (!s) return WAIT
    if (p.controls[e.n]) { const v = typedOf(p, e.n, c); return typeof v === "string" && /^(date|time)$/.test(p.controls[e.n].kind) ? unix(v, c.now) : v }
    if (p.keeps[e.n]) { const r = as("rows", own(own(c.env, "typed"), e.n)) || []; return e.path[0] === "count" ? r.length : r }
    if (p.sources[e.n]) return reading(p, e.n, e.path[0], c)
    if (s.k === "call") return WAIT
    if (e.path.length) return WAIT
    if (!(e.n in c.memo)) c.memo[e.n] = val(p, s, c)
    return c.memo[e.n]
}
function reading(p, n, field, c) {
    const a = asked(p, n, c); if (isSign(a)) return a
    const r = own(own(c.env, "read"), a.key), g = p.T.sources[a.source].gives[field]; if (!r || !g) return WAIT
    const why = own(r, "silent"); if (why) return sign(/^Waits for your /.test(why) ? { ask: line(why) } : { silent: line(why) })
    const at = Number(own(r, "at")) || 0, pace = a.every && Math.max(a.every, Number(own(c.env, "pace")) || 0)
    c.at = Math.max(c.at, at); c.pace = Math.max(c.pace, pace); if (pace && c.now - at > 3 * pace) c.old = Math.max(c.old, Math.round(c.now - at))
    const x = own(own(r, "v"), field), v = as(g.is, x), more = Number(own(own(r, "v"), "more")) || 0; if (more > 0 && Array.isArray(v)) c.cut.set(v, more); return v === null ? sign({ silent: line(own(x, "silent") || "it does not say") }) : v
}
function inRow(row, f, cols) { const v = as(cols.f[f] ? cols.f[f].k : "any", own(row, f)); return v === null ? sign({ silent: cols.f[f] || own(row, f) !== undefined ? "it does not say" : "no column " + f }) : v }
const day = t => { const d = new Date(t * 1000); return d.getFullYear() * 400 + d.getMonth() * 32 + d.getDate() }
function many(p, e, c) {
    const r = val(p, e.v[0], c); if (isSign(r)) return r
    if (e.n === "@Round") { const n = Math.pow(10, e.places), v = Math.round(r * n) / n; return typeof r === "number" && Number.isFinite(v) ? v : sign({ silent: "it is not a number" }) }
    if (!Array.isArray(r)) return sign({ silent: "it does not say" })
    if ((c.left -= r.length + 1) < 0) return sign({ silent: "there is too much to add up" })
    // A source gives the first rows of many. How many there are it says; what they come to nobody knows, but for the end that they are sorted from
    const more = c.cut.get(r) || 0, part = () => sign({ silent: more === Infinity ? "not all rows are here" : `only ${digits(r.length, 0)} of ${digits(r.length + more, 0)} rows are here` })
    if (e.n === "@Count") return more === Infinity ? part() : r.length + more
    const cols = { f: e.f }, get = x => inRow(x, e.c, cols)
    if (e.n === "@Today") { const d = day(c.now), of = r.filter(x => { const t = get(x); return typeof t === "number" && day(t) === d }); if (more) c.cut.set(of, Infinity); return of }
    if (!r.length) return e.n === "@Sum" ? 0 : sign({ silent: "nothing is there yet" })
    if (e.n === "@First") return get(r[0])
    if (e.n === "@Last") return more ? part() : get(r[r.length - 1])
    const v = r.map(get), good = v.filter(x => typeof x === "number"), no = v.length - good.length
    if (!good.length) return v.find(isSign) || sign({ silent: e.c + " is not a number" })
    if (no) return sign({ silent: `${digits(no, 0)} of ${digits(v.length, 0)} rows have no number under ${heading(e.c)}` })
    if (more && !(r.length > 1 && e.n === "@Max" && good.every((x, i) => !i || x <= good[i - 1]) || r.length > 1 && e.n === "@Min" && good.every((x, i) => !i || x >= good[i - 1]))) return part()
    return e.n === "@Min" ? good.reduce((a, b) => Math.min(a, b)) : e.n === "@Max" ? good.reduce((a, b) => Math.max(a, b)) : work("/", good.reduce((a, b) => a + b, 0), e.n === "@Avg" ? good.length : 1)
}
function value(p, e, env, row) { return e && e[MADE] === true ? val(p, e, context(p, env, row, row && { f: map() })) : { silent: "it can not be read" } }

// ---- words --------------------------------------------------------------------------------------------------------------------
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
function digits(v, places) {
    const t = Math.abs(v).toFixed(places), i = t.indexOf("."), n = i < 0 ? t : t.slice(0, i), f = i < 0 ? "" : t.slice(i)
    return (v < 0 && Number(t) ? "-" : "") + (n.length > 21 ? n : n.replace(/\B(?=(\d{3})+$)/g, ",")) + f
}
const short = (v, places) => digits(v, places).replace(/\.0+$|(\.\d*[1-9])0+$/, "$1")
const few = v => short(v, Math.abs(v) < 99.95 ? 1 : 0)
function long(min) { const m = Math.round(Math.abs(min)), d = Math.floor(m / 1440); return d > 1 ? digits(d, 0) + " days" : m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "") }
function clock(s) { const d = new Date(s * 1000), h = d.getHours(); return (h % 12 || 12) + ":" + String(d.getMinutes()).padStart(2, "0") + (h < 12 ? " AM" : " PM") }
// What is still to come after midnight: without this word, "5:00 PM" at night means the one that is over. Not if the words around it say it
function next(v, now, words) { return !/\btomorrow\b/i.test(words) && typeof v === "number" && v > now && v - now < 86400 && day(v) !== day(now) ? "tomorrow" : "" }
function date(s, now) { const d = new Date(s * 1000); return Number.isFinite(d.getTime()) ? MONTHS[d.getMonth()] + " " + d.getDate() + (d.getFullYear() === new Date(now * 1000).getFullYear() ? "" : ", " + d.getFullYear()) : "–" }
const ticks = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0") }
// [figure, unit]
function figure(v, u, now) {
    if (typeof v === "boolean") return [v ? "Yes" : "No", ""]
    if (typeof v !== "number") return [line(v), ""]
    if (u === "time") { const t = day(v) === day(now) || v > now && v - now < 86400 ? clock(v) : date(v, now); return / [AP]M$/.test(t) ? t.split(" ") : [t, ""] }
    if (u === "bit/s" || u === "byte") { const n = u === "byte" ? ["bytes", "KB", "MB", "GB", "TB"] : ["bit/s", "kbit/s", "Mbit/s", "Gbit/s", "Tbit/s"]; let i = u === "byte" || !v ? 0 : 1; v /= i ? 1000 : 1; while (Math.abs(v) >= 999.5 && i < 4) { v /= 1000; i++ } return [i ? few(v) : digits(v, 0), !v && u === "bit/s" ? "kbit/s" : n[i]] }
    if (u === "%" || u === "°F") return [digits(v, u === "%" && v && Math.abs(v) < 0.95 ? 1 : 0) + u, ""]
    if (u === "$") return [(v < 0 ? "-$" : "$") + digits(Math.abs(v), 2), ""]
    if (u === "min") return [(v < 0 ? "-" : "") + long(v), ""]
    if (u === "W") return [few(v), "W"]
    if (u) return [digits(v, 0), u]
    return [short(v, Math.abs(v) < 1 ? 3 : 2), ""]
}
const unitOf = t => t.k === "time" ? "time" : t.k === "any" ? "" : t.u === "?" ? "" : t.u
function say(v, u, now) { return v === null || v === undefined || typeof v === "object" ? "–" : figure(v, u, now).filter(x => x).join(" ") }
function cell(v, u, now) { return line(say(v, u, now)) }
function heading(n) { return n === "words" ? "What" : n[0].toUpperCase() + n.slice(1).replace(/_/g, " ") }
const base = f => { const s = String(f).replace(/\/+$/, ""); return line(s.slice(s.lastIndexOf("/") + 1) || s, 80) }
const seen = (v, t, now) => t.k === "file" || t.k === "folder" ? base(v) : cell(v, unitOf(t), now)

// Her words with the values in their places. Only what she wrote herself is looked through for braces, never what was read
function filled(p, x, c) {
    if (isRef(x) && p.st[x.n] && /^(lit|pick)$/.test(p.st[x.n].k)) return filled(p, p.st[x.n], c)
    if (x.k === "pick") { const t = val(p, x.c, c); return isSign(t) ? t : filled(p, t ? x.a : x.b, c) }
    if (!x.fill) return val(p, x, c)
    let out = ""
    for (const f of x.fill) { if (typeof f === "string") { out += f; continue } const v = val(p, f, c); if (isSign(v)) return v; out += seen(v, f.t, c.now); if (f.t.k === "time" && next(v, c.now, x.fill)) out += " tomorrow"; if (out.length > 8000) break }
    return out
}

// What sources are called in our words, how often they are read, and what their fields are called
const SOURCES = {
    time: "The clock", battery: "The battery", cpu: "The processor", memory: "The memory", graphics: "The NVIDIA chip", disk: "The disk", net: "Traffic of this computer", programs: "Programs of this computer", reach: "The site", wifi: "The Wi-Fi",
    bluetooth: "Bluetooth", sound: "The sound", media: "What is playing", files: "Files in a folder", file: "A file", table: "A table from a file", git: "A repository", service: "A service", log: "The log of a service", job: "A running program", weather: "weather.gov", web: "A web address", serial: "A connected device", own: "A small program of this piece",
    devices: "Your devices", here: "This laptop's place", heard: "What your devices heard"
}
const often = s => !s ? "at each change" : s === 1 ? "every second" : s < 60 ? `every ${s} seconds` : s < 120 ? "every minute" : s < 3600 ? `every ${Math.round(s / 60)} minutes` : s < 7200 ? "every hour" : `every ${Math.round(s / 3600)} hours`
function comes(p, n, now) { const s = p.sources[n], at = s.args.at && s.args.at.k === "lit" && next(unix(s.args.at.v, now), now) ? ` for tomorrow, ${clock(unix(s.args.at.v, now))}` : "", a = s.args.address || s.args.host || s.args.in || s.args.file || s.args.folder, v = a && a.k === "lit" ? s.source === "web" ? HOST.exec(a.v)[1] : line(a.v, 60) : ""; return s.source === "reach" && v ? { router: "The router", internet: "The internet" }[v] || v : SOURCES[s.source] + (v ? ": " + v : "") + at }
const seeing = p => p.order.filter(n => p.parts[n].part === "Camera")
function foot(p, now) {      // also below a card that reads nothing: whatever its title says, it is a piece
    const by = {}; if (seeing(p).length) by["only in the middle"] = ["The camera"]; for (const n of p.looks) { const k = often(p.sources[n].every), l = by[k] = by[k] || [], w = comes(p, n, now); if (!l.includes(w)) l.push(l.length ? w.replace(/^The /, "the ") : w) }
    const all = Object.keys(by).map(k => by[k].join(", ") + ", " + k); return !all.length ? "This piece reads nothing" : all.slice(0, 2).join(". ") + (all.length > 2 ? `. ${all.length - 2} more` : "")
}

// What a press does: short for the row and the hexagon, long for what stands below a button. x is the pressed row
const some = (a, w) => a.files.length === 1 ? base(a.files[0]) : digits(a.files.length, 0) + " " + w
const DOES = {
    "piece.open": a => ["Open " + line(a.name, 40)], "web.open": a => ["Open " + (HOST.exec(a.link) || [])[1]], "file.open": a => ["Open " + base(a.file)], "program.open": a => ["Open " + line(a.name, 40)], "copy": a => ["Copy " + (a.value.length < 30 ? line(a.value) : "this")], "ask": () => ["Ask Astrid"],
    "media.play": () => ["Play or pause"], "media.next": () => ["Next"], "media.back": () => ["Back"], "sound.volume": a => [`Set the volume to ${digits(a.to, 0)}%`], "screen.light": a => [`Set the light to ${digits(a.to, 0)}%`], "power.mode": a => ["Switch to " + line(a.to, 40)],
    "timer.start": () => ["Start the timer"], "timer.stop": () => ["Stop the timer"], "list.add": a => [`Add ${line(a.words, 40)}`], "keep.add": () => ["Note it"], "world.show": () => ["Show it in the world"],
    "file.copy": a => ["Copy " + some(a, "files"), `Copies ${some(a, "files")} into ${base(a.to)}. The originals stay.`], "file.trash": a => [`Move ${base(a.file)} to the trash`, `Moves ${base(a.file)} to the trash. It can be brought back.`],
    "pictures.copy": (a, x, p) => [`Make ${a.files.length === 1 ? "a small copy" : digits(a.files.length, 0) + " small copies"}`, `Writes ${a.files.length === 1 ? "a copy" : digits(a.files.length, 0) + " copies"} into Pictures/${line(p.title, 60)}. The originals stay.`],
    "picture.save": a => [`Save ${line(a.name, 40)}`, `Writes a new picture, ${line(a.name, 40)}, into Pictures.`], "table.save": a => ["Save as a table", `Writes ${digits(a.rows.length, 0)} rows into a new file, ${line(a.name, 40)}.`],
    "list.clear": () => ["Clear the list", "Empties the list. It can be brought back."], "keep.remove": () => ["Take this out", "Takes out this row. It can be brought back."],
    "program.end": (a, x) => { const n = as("text", own(x, "name")); return [`Close ${n ? line(n, 40) : "this program"}`, "Asks the program to close, after your yes."] }, "service.restart": a => [`Restart ${line(a.name, 40)}`, `Starts ${line(a.name, 40)} again, after your yes.`],
    "system.install": a => ["Install " + line(list(a.names), 60), "Hold Super+Y to allow it."], "system.remove": a => ["Remove " + line(list(a.names), 60), "Hold Super+Y to allow it."], "system.update": () => ["Update the system", "Hold Super+Y to allow it."], "system.service": a => [line(a.verb + " " + a.name, 60), "Hold Super+Y to allow it."]
}
const ASKS = { free: "At once", told: "At once, with Undo. In the mode Ask it asks first", asked: "Asks first", held: "Waits until you hold Super+Y" }

const doing = (P, which) => which === undefined || which === null ? P.action : own(P.acts, which)
function act(p, n, env, row, which) {
    const P = p.parts[n]; if (!P || !P.part) return { no: "This part could not be made" }
    const c = context(p, env, row, null)
    if (P.part === "Link") { const typed = {}, v = hand(p, P.args.to, "link", c, typed); return isSign(v) ? { no: why(v) } : { action: "web.open", args: { link: v }, typed } }
    if (P.part === "Map") { const at = as("point", own(row, P.where)); return at ? { action: "world.show", args: { at }, typed: {} } : { no: "Choose one of them" } }
    const d = doing(P, which); if (!d) return { no: "It does nothing" }
    const args = {}, typed = {}
    if (P.part === "Table") { if (row === null || typeof row !== "object") return { no: "Choose a row" }; c.cols = { f: P.t.rows.f } }
    for (const k in d.args) { const a = d.args[k]; a.e.t = a.t; const v = hand(p, a.e, a.is, c, typed); if (isSign(v)) return { no: why(v) }; args[k] = v }
    if (Array.isArray(args.files) && !args.files.length) return { no: "There are no files" }
    if (p.controls[n]) typed[n] = own(own(env, "typed"), n)
    return { action: d.name, args, typed }
}
function why(v) { return v.need || v.ask || (v.wait ? "It is still being read" : "No reading: " + v.silent) }
function press(p, n, env, row) { const a = act(p, n, env, row); return a.no ? "" : DOES[a.action](a.args, row, p)[0] }

// ---- what is drawn ------------------------------------------------------------------------------------------------------------
function shown(p, n, env) {
    const P = p.parts[n], o = { part: P ? P.part : "", label: P ? P.label || "" : "", mark: P ? P.mark : "", old: 0, silent: "", need: "", wait: false, press: "", words: "" }
    if (!o.part) { if (!p.open) o.words = "This part could not be made"; return o }
    const c = context(p, env), A = P.args, t = P.t, now = c.now
    const get = (e, q) => { const v = e ? val(p, e, c) : null; if (!isSign(v)) return v; if (!q) { if (v.wait) o.wait = true; else if (v.silent) o.silent = v.silent; else o.need = v.need || v.ask } return null }
    const later = v => { if (next(v, now, o.label)) o.label = o.label && o.label !== p.title ? o.label + ", tomorrow" : "Tomorrow" }
    const put = (v, ty) => { if (ty.k === "time") later(v); const f = v === null ? ["–", ""] : ty.k === "file" || ty.k === "folder" ? [base(v), ""] : figure(v, unitOf(ty), now); o.figure = f[0]; o.unit = f[1] }
    const share = () => { const i = p.long.indexOf(n); return i < MOST.rows ? Math.max(1, Math.floor(MOST.rows / p.long.length)) : 0 }, more = (all, most) => all > most ? digits(all - most, 0) + " more" : ""
    const pressed = () => { const a = act(p, n, env); if (a.no) { o.no = a.no; return } const w = DOES[a.action](a.args, null, p); o.press = w[0]; o.words = w[1] || "" }
    switch (o.part) {
    case "Card": o.title = p.title; o.foot = foot(p, now); break
    case "Box": o.title = p.title; o.foot = foot(p, now); o.gives = {}; o.does = {}
        for (const k in P.gives) { const v = get(P.gives[k].e); o.gives[k] = v === null ? null : P.gives[k].t.k === "file" ? { file: v } : Array.isArray(v) ? v.slice(0, MOST.rows) : seen(v, P.gives[k].t, now) }
        for (const k in P.acts) { const a = act(p, n, env, null, k); o.does[k] = a.no ? "" : DOES[a.action](a.args, null, p)[0] } break
    case "Text": { const v = filled(p, A.words, c); if (isSign(v)) { if (v.wait) o.wait = true; else if (v.silent) o.silent = v.silent; else o.need = v.need || v.ask } else o.words = typeof v === "string" ? v.slice(0, 8000).replace(UNSEEN, "") : seen(v, t.words, now) } break
    case "Stat": put(get(A.value), t.value); if (A.note) { const v = get(A.note, true); o.note = v === null ? "" : seen(v, t.note, now) } else o.note = ""; break
    case "State": { const v = get(A.good), w = v ? "yes" : "no", x = v === null ? null : get(A[w], true); o.on = v; o.words = v === null ? "" : x === null ? v ? "Yes" : "No" : seen(x, t[w], now) } break
    case "Progress": { const v = get(A.value), all = get(A.of); put(v, t.value); o.of = v === null || all === null ? "" : seen(all, t.of.u ? t.of : Object.assign({}, t.of, { u: t.value.u }), now); o.share = v === null || !(all > 0) ? 0 : Math.max(0, Math.min(1, v / all)) } break
    case "Trend": o.value = get(A.value); o.raw = unitOf(t.value); put(o.value, t.value); o.at = c.at; o.pace = c.pace; o.minutes = A.minutes ? t.minutes.fix : 5; break
    case "Chart": case "Table": {
        const all = get(A.rows) || [], line = o.part === "Chart" && t.shape && t.shape.fix === "line", most = line ? MOST.points : share(), cols = { f: t.rows.f }
        const at = (x, k) => { const v = inRow(x, k.name, cols); return isSign(v) ? null : v }
        const r = o.part === "Table" ? (t.rows.kept ? all.slice().reverse() : all).slice(0, most) : P.cols[0].t.k === "time" && most ? all.slice(-most) : all.slice(0, most)       // of what was noted the newest first
        o.more = all.length > most ? more(all.length + (c.cut.get(all) || 0), most) : ""
        if (o.part === "Chart") { o.shape = t.shape ? t.shape.fix : "bars"; o.weight = t.weight ? t.weight.fix : "normal"
            o.rows = r.map(x => { const v = at(x, P.cols[1]), m = at(x, P.cols[0]); return { name: m === null ? "–" : seen(m, P.cols[0].t, now), value: typeof v === "number" ? v : null, words: v === null ? "–" : seen(v, P.cols[1].t, now) } }) }
        else {
            o.columns = P.cols.map(k => ({ name: k.name, title: heading(k.name), right: k.t.k === "number" || k.t.k === "any" && typeof own(r[0], k.name) === "number" }))
            o.rows = r.map(x => { const cells = P.cols.map(k => { const v = at(x, k); return v === null ? "–" : seen(v, k.t, now) }), id = own(x, "process") || own(x, "file") || own(x, "when"); return { cells, id: id === undefined || typeof id === "object" ? cells[0] : String(id), row: x } })
            const rest = P.look && p.sources[P.look] && p.T.sources[p.sources[P.look].source].gives.rest && P.cols.some(k => k.t.u === "bit/s") ? reading(p, P.look, "rest", c) : 0
            // A figure beside it is of one second. What a program had is worked out over the whole time between two looks, and that is said
            const look = P.look && p.sources[P.look]; o.rest = [look && look.source === "programs" && P.cols.some(k => k.t.u === "bit/s" || k.name === "use") && look.every > 1 ? "Average of " + often(Math.max(look.every, Number(own(c.env, "pace")) || 0)).replace("every", "the last") : "", rest > 0 ? "Not known by program: " + say(rest, "bit/s") : ""].filter(x => x).join(". ")
        }
        if (r.length && P.cols.every(k => !cols.f[k.name] && own(r[0], k.name) === undefined)) o.silent = "no column " + P.cols[0].name
    } break
    case "Lines": { const v = get(A.value); o.words = v === null ? "" : String(v).slice(-20000) } break
    case "Picture": o.file = get(A.file) || ""; break
    case "Map": {
        const all = get(A.rows), most = share(), cols = { f: t.rows.f }, on = (all || []).filter(x => as("point", own(x, P.where))), word = (x, k) => { const v = cols.f[k] ? inRow(x, k, cols) : null; return v === null || isSign(v) ? "" : seen(v, cols.f[k], now) }
        o.rows = on.slice(0, most).map(x => ({ name: word(x, "name") || word(x, "place"), words: [word(x, "note") || word(x, "name") && word(x, "place"), word(x, "when")].filter(w => w).join(", "), at: own(x, P.where).slice(0, 2), row: x }))
        o.more = more(on.length + (c.cut.get(all) || 0), most); if (all) o.words = on.length ? digits(on.length, 0) + " on the map" : "Nothing on the map"
    } break
    // Whether it may, only the keeper knows, and a word of long ago is none
    case "Camera": { const r = own(own(env, "read"), camera(p, n).key), why = own(r, "silent"); o.device = ""; if (why) o.need = line(why); else if (r && now - r.at < 30) o.device = line(own(own(r, "v"), "device") || ""); else o.wait = true } break
    case "Time": { let v = get(A.value); if (typeof v === "string") v = unix(v, now); const as_ = t.as ? t.as.fix : "", far = v === null ? 0 : (v - now) / 60; if (!/left|gone|date/.test(as_)) later(v)
        const w = v === null ? "–" : as_ === "left" ? far <= 0 ? "Over" : long(far) : as_ === "gone" ? long(Math.max(0, -far)) : as_ === "clock" ? clock(v) : as_ === "date" ? date(v, now) : say(v, "time", now)
        const ap = / [AP]M$/.test(w); o.figure = ap ? w.slice(0, -3) : w; o.unit = ap ? w.slice(-2) : ""; o.until = /left|gone/.test(as_) && v !== null ? v : 0 } break
    case "Link": { const a = act(p, n, env); if (a.no) o.no = a.no; o.to = (isRef(A.to) ? p.st[A.to.n] : A.to).v; o.words = HOST.exec(o.to)[1]; o.press = "Open " + o.words } break
    case "Button": o.kind = P.action.kind; pressed(); break
    case "Field": case "Choice": case "Slider": {
        const v = typedOf(p, n, c), s = isSign(v), kind = p.controls[n].kind; o.value = s ? null : v; o.goes = p.goes[n] ? "Goes to " + p.goes[n] : ""
        if (s) { if (v.wait) o.wait = true; else if (v.silent) o.silent = v.silent; else o.need = v.need || v.ask }
        if (o.part === "Choice") o.options = P.options
        else if (o.part === "Slider") { o.from = get(A.from); o.to = get(A.to); const d = o.to - o.from; o.step = Number.isInteger(o.from) && Number.isInteger(o.to) && d >= 5 ? 1 : Math.pow(10, Math.floor(Math.log10(d || 1)) - 2); o.words = s ? "" : seen(v, { k: "number", u: t.start.u === "?" ? "" : t.start.u || t.to.u }, now) }
        else { const f = kind === "folder" && Object.values(p.sources).find(x => x.source === "files" && isRef(x.args.in) && x.args.in.n === n); o.kind = kind; o.holds = f && f.args.kind ? f.args.kind.v : ""; o.words = s ? "" : kind === "file" || kind === "folder" ? base(v) : kind === "date" || kind === "time" ? kind === "date" ? date(unix(v, now), now) : CLOCK.test(v) ? clock(unix(v, now)) : date(unix(v, now), now) + ", " + clock(unix(v, now)) : say(v, kind === "money" ? "$" : kind === "minutes" ? "min" : "", now) }
        if (P.action) { const a = act(p, n, Object.assign({}, env, { typed: Object.assign({}, own(env, "typed"), { [n]: s ? undefined : v }) })); if (!a.no) o.press = DOES[a.action](a.args, null, p)[0] }
    } break
    case "List": { const all = typedOf(p, n, c), most = share(); o.rows = all.slice(0, most).map(x => ({ words: line(as("text", own(x, "words")) || ""), done: own(x, "done") === true })); o.more = more(all.length, most) } break
    case "Timer": {
        const v = own(own(env, "typed"), n), num = k => Number(own(v, k)) || 0, m = num("until") || num("left") ? num("minutes") || get(A.minutes) : get(A.minutes), until = num("until"), left = until > now ? until - now : num("left")
        o.minutes = m; o.running = until > now; o.until = o.running ? until : 0; o.rang = num("rang") || (until && until <= now ? until : 0)
        o.figure = m === null ? "–" : ticks(left || (o.rang ? 0 : m * 60)); o.share = m ? Math.min(1, left ? left / (m * 60) : o.rang ? 0 : 1) : 0; o.words = o.rang && !o.running ? "Rang at " + clock(o.rang) : o.running ? "Rings at " + clock(until) : ""
    } break
    case "Hours": {
        const v = own(own(env, "typed"), n), since = Number(own(v, "since")) || 0, d = new Date(now * 1000), from = k => new Date(d.getFullYear(), d.getMonth(), d.getDate() - k).getTime() / 1000
        const spans = (as("rows", own(v, "spans")) || []).filter(x => Array.isArray(x) && x[1] > x[0]).concat(since && since < now ? [[since, now]] : []), after = a => spans.reduce((s, x) => s + Math.max(0, x[1] - Math.max(x[0], a)), 0)
        o.since = since; o.running = since > 0; if (since) { const s = Math.max(0, now - since); o.figure = Math.floor(s / 3600) + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + ":" + String(Math.floor(s % 60)).padStart(2, "0") }
        o.today = long(after(from(0)) / 60); o.week = long(after(from(d.getDay())) / 60); if (!since) o.figure = o.today
    } }
    o.old = c.old; return o
}

// The camera is asked for like a source, and for each piece by itself, but nothing in a text can name it as one
function camera(p, n) { const d = p.parts[n].t.device, args = d ? { device: d.fix } : {}; return { key: keyOf("camera", args, {}) + " " + p.title, source: "camera", args, typed: {}, every: 0, of: n } }
function wants(p, env) { const c = context(p, env); return seeing(p).map(n => camera(p, n)).concat( p.looks.map(n => asked(p, n, c)).filter(a => !isSign(a)).map(a => ({ key: a.key, source: a.source, args: a.args, typed: a.typed, every: a.every, of: a.of }))) }
function alerts(p, env) {
    const c = context(p, env), out = []
    for (const a of p.alerts) { const s = asked(p, a.source, c); let v = val(p, a.than, c); if (a.at && typeof v === "string") v = unix(v, c.now); if (!isSign(s) && !isSign(v)) out.push({ words: a.words, source: s.source, args: s.args, field: a.field, is: a.is, than: v }) }
    return out
}
// The back of a card: each figure with where it comes from and how it is worked out, each button with what it does
function back(p, T, env) {
    const out = [], c = context(p, env)
    const look = (e, names, sums, deep) => {
        if (deep > 20) return
        if (e.k === "ref") {
            const s = p.st[e.n]; if (p.sources[e.n]) { if (!names.includes(e.n)) names.push(e.n) } else if (s && !p.controls[e.n] && !p.keeps[e.n] && s.k !== "call" && !sums.some(x => x.startsWith(e.n + " = "))) { if (s.k !== "lit") sums.push(e.n + " = " + wrote(s)); look(s, names, sums, deep + 1) }
        }
        for (const x of [e.a, e.b, e.c].concat(e.k === "obj" ? e.v.map(y => y[1]) : Array.isArray(e.v) ? e.v : [], (e.fill || []).filter(f => typeof f === "object"))) if (x && x.k) look(x, names, sums, deep + 1)
    }
    for (const n of (p.root === "Box" ? ["root"] : []).concat(p.order, p.alerts.map(a => a.name))) {
        const P = p.parts[n], al = p.alerts.find(a => a.name === n); if (al) { const r = own(own(env, "read"), (asked(p, al.source, c) || {}).key); out.push({ of: n, says: al.words, source: comes(p, al.source, c.now), every: "every minute at most", at: Number(own(r, "at")) || 0, sum: `${heading(al.field)} ${al.is} ${al.than.k === "lit" ? seen(al.than.v, gives(T.sources[p.sources[al.source].source].gives[al.field]), c.now) : wrote(al.than)}` }); continue }
        if (!P.part) continue
        if (P.part === "Camera") out.push({ of: n, says: P.label, source: "The camera", every: "only in the middle", at: 0, sum: "nothing of it is kept, and nobody else gets it" })
        const A = P.args, first = A.rows || A.value || A.good || A.words || A.file || A.minutes
        for (const [says, e] of P.gives ? Object.keys(P.gives).map(k => [k, P.gives[k].e]) : first && !p.controls[n] || P.part === "Timer" ? [[P.label, first]] : []) {      // of a Box each thing that its page is given
            const names = [], sums = []; look(e, names, sums, 0); if (A.of) look(A.of, names, sums, 0)
            const ats = names.map(x => asked(p, x, c)).map(a => isSign(a) ? 0 : Number(own(own(own(env, "read"), a.key), "at")) || 0).filter(x => x)
            out.push({ of: n, says: says || line(P.cols ? P.cols.map(k => heading(k.name)).join(", ") : P.part === "Text" ? wrote(e) : P.part, 120), source: names.map(x => comes(p, x, c.now)).join(", ") || (P.mark && P.mark !== "not measured" ? P.mark : "written"), every: names.map(x => often(p.sources[x].every)).filter((x, i, a) => a.indexOf(x) === i).join(", "), at: ats.length ? Math.min(...ats) : 0, sum: (e.k === "ref" ? [] : [wrote(e)]).concat(A.of ? ["of " + wrote(A.of)] : [], sums).join("; ") })
        }
        const all = P.acts ? Object.keys(P.acts).map(k => [k, P.acts[k]]) : P.action ? [[undefined, P.action]] : []
        for (const x of all) { const a = /^(Table|Map)$/.test(P.part) ? { no: "row" } : act(p, n, env, null, x[0]), w = a.no ? null : DOES[a.action](a.args, null, p); out.push({ of: n, says: x[0] || P.label, does: w ? w[1] || w[0] : wordless(x[1]), asks: ASKS[x[1].kind] }) }
    }
    return out
}
// What an order does before its arguments are known
function wordless(d) { return ({ "program.end": "Asks the program of the pressed row to close", "file.trash": "Moves the file of the pressed row to the trash", "file.open": "Opens the file of the pressed row", "keep.remove": "Takes out the pressed row", "world.show": "Shows the pressed one in the world", "pictures.copy": "Writes small copies of the pictures. The originals stay" })[d.name] || d.name.replace(".", ", ") }

// ---- changing a text ----------------------------------------------------------------------------------------------------------
const drawn = k => k.toks.length > 1 && k.toks[0][0] === "w" && k.toks[1][0] === "(" && /^[A-Z]/.test(k.toks[0][1])
// A change replaces lines of the same name, `name = null` takes one out, and what root no longer reaches falls out, except an Alert. A new part that
// nobody listed stays, so that the check can say so. Root comes first and each source right before its first use: so the first figure is there soonest
function merge(text, change) {
    const a = apart(text), b = apart(change), st = new Map(), changed = [], fresh = [], head = []
    for (const k of a.items) if (k.name) { if (k.toks.length) st.set(k.name, k) } else if (k.raw.trim() && !k.wrong) head.push(k.raw)
    for (const k of b.items) {
        if (!k.name || k.cut && k.last || k.open > 0 && b.items[b.items.length - 1] === k) continue
        const had = st.get(k.name), gone = k.toks.length === 1 && k.toks[0][1] === "null" && k.toks[0][0] === "w"
        if (gone ? !had : had && had.raw.trim() === k.raw.trim()) continue
        if (gone) st.delete(k.name); else { if (!had) fresh.push(k.name); st.set(k.name, k) }
        changed.push(k.name)
    }
    const uses = new Map(); for (const [n, k] of st) uses.set(n, names(k).filter(x => st.has(x) && x !== n))
    const reach = new Set(), go = n => { const todo = [n]; while (todo.length) { const x = todo.pop(); if (!reach.has(x)) { reach.add(x); todo.push(...uses.get(x)) } } }
    if (st.has("root")) { go("root"); for (const [n, k] of st) if (drawn(k) && (k.toks[0][1] === "Alert" || fresh.includes(n) && !/^(Source|Keep|Do)$/.test(k.toks[0][1]))) go(n) } else for (const n of st.keys()) go(n)
    const out = [], put = new Set(), isSource = n => drawn(st.get(n)) && st.get(n).toks[0][1] === "Source"
    const emit = n => { if (put.has(n)) return; put.add(n); if (n !== "root") for (const s of uses.get(n)) if (isSource(s)) emit(s); out.push(st.get(n).raw.trim()) }
    if (st.has("root")) emit("root")
    for (const n of st.keys()) if (reach.has(n) && !isSource(n)) emit(n)
    for (const n of st.keys()) if (reach.has(n)) emit(n)
    let rest = ""; const scripts = Object.assign(map(), a.scripts, b.scripts), page = b.page || a.page
    if (b.page && b.page !== a.page) changed.push("page")
    if (page) rest += "--- page\n" + page.replace(/\n*$/, "\n")
    for (const s in scripts) { if (b.scripts[s] && b.scripts[s] !== a.scripts[s]) changed.push(s); rest += "--- " + s + "\n" + scripts[s].replace(/\n*$/, "\n") }
    // What fits nowhere is said, or she would tell of a change that nobody sees. A single line of a page has no place of its own
    const inside = (a.page || Object.keys(a.scripts).length) && !b.rest, lost = b.items.filter(k => inside ? k.wrong || k.name && !reach.has(k.name) && !a.items.some(x => x.name === k.name) : k.wrong)
        .map(k => inside ? ["page", "a page or a script is sent whole: its line --- page, then all of it. Nothing has changed", k.line] : ["line " + k.line, "a line has to be name = something", k.line])
    return { text: head.concat(out).join("\n") + "\n" + rest, changed, lost: inside ? lost.slice(0, 1) : lost }
}

// What was typed meets the new text. She was sent the text with the present values in it (`present` in keeper.py): a start that is another one than she was
// sent is her wish and counts, any other leaves what the person typed. Of a list she was sent the open things. A part inside another line was sent as it is
function meets(text, change, typed, T) {
    const old = read(text, T), m = merge(text, change), p = read(m.text, T), out = {}
    for (const n in p.controls) {
        let v = own(typed, n); const c = p.controls[n], was = old.controls[n]; if (v === undefined || !was || was.part !== c.part) continue
        const st = q => { const e = q.parts[n].args.start; return e ? print(e) : "" }, sent = old.parts[n].in === n && !(old.parts[n].t.start || {}).read && v !== null
        if (m.changed.includes(p.parts[n].in)) {
            if (c.part === "List") {
                const had = (Array.isArray(v) ? v : []).map(x => ({ words: line(own(x, "words") || ""), done: own(x, "done") === true })), fix = q => q.parts[n].t.start ? q.parts[n].t.start.fix : [], a = sent ? had.filter(x => !x.done).map(x => x.words) : fix(old), b = fix(p)
                for (const x of had) if (a.includes(x.words) && !b.includes(x.words)) x.done = true; else if (!a.includes(x.words) && b.includes(x.words)) x.done = false
                v = had.concat(b.filter(w => !had.some(x => x.words === w)).map(w => ({ words: w, done: false })))
            } else if (c.part === "Timer") {
                const m = p.parts[n].t.minutes.fix, old = Number(own(v, "minutes")) || old.parts[n].t.minutes.fix
                if (m > 0 && old > 0 && m !== old) { const by = (m - old) * 60; v = Object.assign({}, v, { minutes: m }); if (v.until) v.until += by; if (v.left) v.left = Math.max(1, v.left + by) }
            } else if (/^(Field|Choice|Slider)$/.test(c.part) && (sent ? print({ k: "lit", v }) : st(old)) !== st(p)) continue
        }
        out[n] = v
    }
    for (const n in p.keeps) if (own(typed, n) !== undefined) out[n] = typed[n]
    return out
}
