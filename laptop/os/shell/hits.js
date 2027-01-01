.pragma library
// What was typed against what there is. Checked by check-line.sh

// Marks that nobody sees, or that turn a line around. Names lose them, or two could look the same; in longer text they are written out
var unseen = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb]|\udb40[\udc00-\udfff]/g
function code(c) { return "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0") }
function plain(s) { return String(s).replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u2028\u2029]/g, code).replace(unseen, code) }
// The last n lines of what a program printed, without its colours
function tail(s, n) { return plain(String(s ?? "").replace(/\u001b\[[0-?]*[ -\/]*[@-~]|\u001b\][^\u0007\u001b]*(\u0007|\u001b\\)/g, "").replace(/\r\n/g, "\n").replace(/[^\n]*\r/g, "")).replace(/\n+$/, "").split("\n").slice(-n).join("\n") }
// More than four accents on a letter, which paint over the rows above. Written out, as Qt does not know \p{M}
var heap = /[\u0300-\u036f\u0483-\u0489\u0591-\u05bd\u0610-\u061a\u064b-\u065f\u06d6-\u06dc\u0e34-\u0e3a\u0e47-\u0e4e\u0f71-\u0f84\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]{5,}/g
// One line: titles and names come from programs, pages and downloads
function flat(t) { return String(t || "").replace(unseen, "").replace(heap, m => m.slice(0, 4)).replace(/[\s\u0000-\u001f\u007f-\u009f\u2800]+/g, " ").trim() }
function brief(t, most) { const s = [...flat(t)]; return s.length > most ? s.slice(0, most - 1).join("").replace(/[\s,.:;]+$/, "") + "…" : s.join("") }        // a name in a sentence, never cut without a sign of it
function fold(t) { return String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }

// How well one word fits one text, both folded: the same 100, starts with it 90, a word in it does 75, inside 50, two letters swapped or one too many 40, its letters in order up to 30, not at all 0
function fit(q, t) {
    let i = t.indexOf(q)
    if (!q || !t || i === 0) return !q || !t ? 0 : t === q ? 100 : 90
    if (i > 0) { for (; i > 0; i = t.indexOf(q, i + 1)) if (/[^a-z0-9]/.test(t[i - 1])) return 75; return 50 }
    if (q.length < 2 || t[0] !== q[0]) return 0
    if (q.length > 4 && slip(q, t)) return 40
    let at = -1; for (const c of q) if ((at = t.indexOf(c, at + 1)) < 0) return 0
    return Math.max(0, 30 - (at + 1 - q.length))
}

// "fierfox", "firrefox": what is between the letters that both begin and end with
function slip(q, t) {
    let i = 0, n = 0; while (q[i] === t[i]) i++; while (n < Math.min(q.length, t.length) - i && q[q.length - 1 - n] === t[t.length - 1 - n]) n++
    const a = q.slice(i, q.length - n), b = t.slice(i, t.length - n); return !b && a.length === 1 || a.length === 2 && b === a[1] + a[0]
}

// The same for all typed words. `names` are what it is called, `others` what people also say for it; "ana" is not in "manager". starts: only where a word begins, or "end" would be "Send" and "pack" "Unpack"; and of what people also say only a whole phrase, or "open this file" would be "delete this file"
function score(q, names, others, starts) {
    const best = w => Math.max(0, ...names.map(t => fit(w, t)).filter(f => !starts || f !== 50), ...(others || []).map(t => { const f = fit(w, t); return f < (starts ? t.includes(" ") ? 100 : 90 : w.length > 3 ? 50 : 75) ? 0 : f * 0.8 }))
    const whole = best(q), words = q.split(/\s+/)
    if (whole > 30 || words.length < 2) return whole && whole - Math.min(5, (names[0] || "").length / 20)
    const each = words.map(best)
    return each.some(s => s < 50) ? whole : each.reduce((a, b) => a + b) / each.length - 10
}

// What a sum comes to: + - * / ^, brackets, "15% of 80", "80 + 15%", and as one says it: "What is 12 times 3.5?". null when it is none
function asked(text) { return text.replace(/^\s*(what is|what['’]s|how much is)\s/i, "").replace(/\s*[?=]\s*$/, "").trim() }
function sum(text) {
    text = asked(text).replace(/\b(plus|minus|times|divided by)\b/gi, w => ({ p: "+", m: "-", t: "*", d: "/" })[w[0].toLowerCase()])
    if (text.length > 200 || /^\s*(19|20)\d\d-[01]\d-[0-3]\d\s*$/.test(text)) return null      // a date is no sum
    const t = text.toLowerCase().replace(/(\d),(?=\d{3})/g, "$1").match(/\d+(\.\d+)?|\.\d+|of|\S/g) || []
    let i = 0, part = false      // part: the last factor was a bare percentage
    const no = () => { throw 0 }, eat = (...c) => c.includes(t[i]) ? t[i++] : ""
    function one() {
        let v = 0
        if (eat("(")) { v = all(); if (!eat(")")) no() } else if (/^[\d.]*\d$/.test(t[i] || "")) v = Number(t[i++]); else no()
        for (part = false; eat("%"); part = true) v /= 100
        return v
    }
    function power() { if (eat("-")) return -power(); const v = one(); return eat("^") ? Math.pow(v, power()) : v }
    function product() { let v = power(); for (let o; (o = eat("*", "x", "×", "/", "÷", part ? "of" : "*")); part = false) v = "/÷".includes(o) ? v / power() : v * power(); return v }
    function all() { let v = product(); for (let o; (o = eat("+", "-", "−"));) { const w = product(), n = part ? v * w : w; v = o === "+" ? v + n : v - n } part = false; return v }
    try { const v = all(); return t.length > 2 && i === t.length && isFinite(v) ? Number(v.toPrecision(12)) : null } catch (e) { return null }
}

// The address to open for something that looks like one, or ""
function address(t) {
    if (/^https?:\/\/[^\s\/]+\S*$/i.test(t)) return t
    if (/^(localhost|(\d{1,3}\.){3}\d{1,3})(:\d+)?(\/\S*)?$/i.test(t)) return "http://" + t
    return /^([a-z0-9-]+\.)+[a-z]{2,24}(:\d+)?(\/\S*)?$/i.test(t) ? "https://" + t : ""
}

// Code between fences in what Astrid writes. A line that begins one: { mark, kind }, and one that ends it. The name of a piece is the first text in its first line
function fence(l) { const m = l.match(/^\s*(```+|~~~+)\s*(\w*)/); return m && { mark: m[1], kind: m[2] } }
function closes(l, mark) { return l.trim().startsWith(mark) && !l.trim().replace(/[`~]/g, "") }
function title(text) { const m = text.match(/^[ \t]*root\s*=\s*\w+\(\s*["“]((?:[^"“”\\\n]|\\.)*)["”]/m); return m ? flat(m[1].replace(/\\(.)/g, "$1")).slice(0, 60) : "" }

// "an hour and a half" says 1 hour 30 minutes, "2 and a half minutes" 2 minutes 30 seconds.
function halves(t) {
    const rest = (unit, part) => " and " + (/^h/i.test(part) ? 30 : 15) + (/^h/i.test(unit) ? " minutes" : " seconds")
    return t.replace(/\b(\S+) and a (half|quarter) (hour|minute)s?\b/gi, (_, n, part, unit) => n + " " + unit + "s" + rest(unit, part)).replace(/\b((hour|minute)s?) and a (half|quarter)\b/gi, (_, all, unit, part) => all + rest(unit, part))
        .replace(/\bthree quarters of an hour\b/gi, "45 minutes").replace(/\b(a )?quarter of an hour\b/gi, "15 minutes")
}
// "Name this Flare harbor": the name, "" when none was typed yet, null when it is about something else
function naming(t) { const m = flat(t).match(/^(?:(?:name|call) (?:this |the )?flare|rename (?:this |the )?flare(?: to)?)(?: (.*))?$/i); return m && short((m[1] || "").replace(/\.$/, "")) }
// "Name this laptop Old harbor": old-harbor, as a network wants it. "" and null as above
function hostname(t) { const m = flat(t).match(/^(?:name|call|rename) (?:this |the |my )?(?:laptop|computer)(?: to)?(?: (.*))?$/i); return m && fold(m[1]).replace(/[^a-z0-9]+/g, "-").replace(/^-+/, "").slice(0, 63).replace(/-+$/, "") }
// "Look at this from my phone", "can I see my screen on the tablet?", "let a device in": somebody wants to see this laptop from another device of theirs. A photo on the phone is something else
var hand = "(?:phone|iphone|android|pixel|tablet|ipad)", device = "(?:(?:my|the|a|an|our|another|this|other) )*(?:(?:new )?(?:" + hand + "|mac|macbook|device)|(?:another|other|work) (?:laptop|computer|pc))", here = "(?: (?:at )?(?:this|it|that|here|everything|(?:(?:my|the|this|that) )+(?:screen|laptop|computer|desktop|window|pc)))?"
var outside_ = [new RegExp("^(?:look|see|show|open|watch|view|share|mirror|cast|send|use|access|reach|get|get in)(?: at| to| into)?(?: me)?" + here + "(?:(?: from| on| with| to) " + device + "| from outside)$"), new RegExp("^use " + device + " to (?:look|see|watch)" + here + "$"), new RegExp("^(?:let|allow|add) " + device + " in$"), new RegExp("^let " + device + " (?:look|see|watch)" + here + "$"), new RegExp("^(?:add|connect|pair|link) (?:my|a|another|the) (?:new )?" + hand + "$"),
    new RegExp("^(?:look at|see|watch|check(?: on)?|follow|keep an eye on) (?:(?:my|the) )?(?!(?:photo|picture|image|video|file|message|mail|note|contact|call)s? )\\S+ (?:from|on) " + device + "$"), new RegExp("^from (?:outside|" + device + ")$")]
function outside(q) { q = q.replace(/[?.!]+$/, "").replace(/^(?:(?:please|can i|could i|how can i|how do i|i want to|i'd like to|let me) )+/, "").replace(/(?: (?:too|now|please|again))+$/, ""); return outside_.some(r => r.test(q)) }
// "Let my phone type", "work from the tablet", "my phone may only look": somebody means what a device of theirs may do here. names: those that are let in, folded. { less, who }: who is one of them, or "" when none was named. null when it is about something else
var words_ = "(?:please|can you|could you|can i|could i|how can i|how do i|i want to|i'd like to|let me|now)"
function said_(q) { return q.replace(/’/g, "'").replace(/[?.!]+$/, "").replace(new RegExp("^(?:" + words_ + " )+"), "").replace(/(?:,? (?:too|now|please|again|from now on))+$/, "") }
function whose_(names) { return "(?:(?:my |the )?(" + names.slice().sort((a, b) => b.length - a.length).map(n => n.replace(/[.*+?^${}()|[\]\\\/-]/g, "\\$&")).join("|") + ")|" + device + ")" }      // a name comes first: a phone may be called "phone"
function works(q, names) {
    const who = whose_(names.length ? names : ["\n"]), does = "(?:type|work|click|write)(?: here| in here| on (?:this|my|the) (?:laptop|computer))?", doing = "(?:typing|working|clicking|writing)(?: here)?", all = "(?:this|it|here|(?:this|my|the) (?:laptop|computer|desktop|screen|pc))", on = " (?:from|with|on) "
    const find = l => { for (const r of l) { const m = said_(q).match(new RegExp("^" + r + "$")); if (m) return m } return null }
    const less = find([who + " (?:may|can|should) (?:only|just) look", "(?:let|allow) " + who + " only (?:to )?look", who + " (?:may not|can't|cannot|must not) " + does, "(?:don't|do not|never) (?:let|allow) " + who + " (?:to )?" + does + "(?: any ?more| any longer)?", "(?:stop|keep) " + who + " from " + doing])
    const more = less ?? find(["(?:let|allow) " + who + " (?:to )?(?:also )?" + does, who + " (?:may|can|should) (?:also )?" + does, "(?:may|can) " + who + " " + does, does + " from " + who, "(?:control|operate) " + all + on + who, "use (?:my|the|this) (?:keyboard|mouse|touchpad|keys)" + on + who])
    return more && { less: !!less, who: more[1] ?? "" }
}
// "Leave it open for my phone until 6", "leave blender open for studio-mac for 2 hours", "I'm leaving, leave everything open for my phone". { who, all, app, when, until }, or null
function leaves(q, names, now) {
    const time = "(?:until|till|for) .+?", m = said_(said_(q).replace(/^i(?:'m| am) (?:leaving|going|off)(?: out| away| home)?(?:,| and)?(?: so)? /, "")).match(new RegExp("^(?:leave|keep) (.{1,60}?) open(?: (" + time + "))? for " + whose_(names.length ? names : ["\n"]) + "(?: (" + time + "))?$"))
    const when = m && (m[4] ?? m[2] ?? ""), end = m && until(when, now); if (!end) return null
    const what = m[1].replace(/^(?:my|the) /, ""), all = /^(?:everything|all|all of it|it all|whole (?:laptop|screen|desktop|computer))$/.test(what)
    return { who: m[3] ?? "", all, app: all || /^(?:it|this|that|here|laptop|computer|desktop|screen|pc|this (?:laptop|computer|screen|window)|window)$/.test(what) ? "" : what, when, until: end }
}
// When that is, { at, most }: the next time the clock shows it, and a bare 6 is morning or evening, whichever comes first. Nothing said: the next full hour that is at least 3 hours away. More than 12 hours are 12 (most). null when it is no time
function until(said, now) {
    const hour = 36e5, last = Math.floor(now / 6e4) * 6e4 + 12 * hour, d = new Date(now); let at = null
    const c = said.replace(/\bnoon$/, "12 pm").replace(/\bmidnight$/, "12 am").replace(new RegExp(" (" + ones.slice(0, 12).join("|") + ")\\b"), (_, w) => " " + (ones.indexOf(w) + 1)).match(/^(?:until|till) (?:about |at )?(\d{1,2})(?:[:.]([0-5]\d))?(?: ?(a|p)\.?m\.?| o'?clock)?$/)
    if (!said) { d.setTime(now + 3 * hour); if (d.getTime() % 6e4 || d.getMinutes()) d.setHours(d.getHours() + 1, 0, 0, 0); at = d.getTime() }
    else if (c) {
        const h = Number(c[1]); if (h > 24 || c[3] && (h < 1 || h > 12)) return null
        const bare = !c[3] && h > 0 && h < 13 && c[1][0] !== "0"; d.setHours(c[3] ? h % 12 + (c[3] === "p" ? 12 : 0) : bare ? h % 12 : h % 24, Number(c[2] ?? 0), 0, 0)
        while (d.getTime() <= now) d.setHours(d.getHours() + (bare ? 12 : 24)); at = d.getTime()
    } else if (/^for .*\b(hours?|hrs?|minutes?|mins?|day|night|week|weekend)\b/.test(said)) { const t = timer(halves("timer " + said)); at = t ? Math.floor((now + t.minutes * 6e4) / 6e4) * 6e4 : /\d (hours|hrs)|day|night|week/.test(said) ? last + 1 : null }
    return at && { at: Math.min(at, last), most: at > last }
}
// The windows that the engine keeps black in every shared picture (etc/niri/config.kdl, block-out-from): from outside nobody could see them. check-hits.js compares both
var black = [["^org\\.keepassxc\\.", ""], ["^astrid-sheet$", "^(Mail|Everything|World)(,|$)"], ["^firefox$", "Private Browsing$"]]
function hidden(w) { return black.some(b => new RegExp(b[0]).test(w?.app_id ?? "") && new RegExp(b[1]).test(w?.title ?? "")) }
// A name somebody gives: one line of at most 60 letters, and none of them cut in half
function short(t) { return [...flat(t)].slice(0, 60).filter(c => c.length > 1 || !/[\ud800-\udfff]/.test(c)).join("").trim() }      // not with /u: in Qt it takes whole emoji for halves
// "Open Firefox" finds what "Firefox" finds, "take a screenshot" and "restart the computer" too what is meant. For score() only: Astrid gets the whole sentence
function bare(q) {
    q = q.replace(/[.!]+$/, ""); const r = q.replace(/^(please )?((open|start|launch|show me|show|go to|switch to|bring up|take|check|connect to|connect|join|change|find|play|watch|look at) )?((the|my|a|an|some) )?/, "").replace(/( (the |my |this )?(computer|laptop|pc))?( now)?( please)?$/, "")
    return r.length > 2 ? r : q      // "Open it" is no order for Krita
}

// What the computer does by itself when it is told: "volume 40", "turn the sound down", "mute", "make it brighter". The same as its keys do. null when it is about something else
var means = { sound: "volume", audio: "volume", louder: "volume up", quieter: "volume down", softer: "volume down", mute: "volume off", unmute: "volume on", brighter: "brightness up", darker: "brightness down", dimmer: "brightness down", dim: "brightness down" }
function level(q) {
    const w = [...new Set(q.split(/[\s%.!]+/).filter(x => !/^(please|set|turn|make|put|the|my|it|is|to|at|percent|a|bit|little|screen|)$/.test(x)).map(x => means[x] ?? x).join(" ").split(" "))], light = w.includes("brightness"), to = w.find(x => /^(up|down|\d{1,3})$/.test(x) || !light && /^(on|off)$/.test(x)), sink = "@DEFAULT_AUDIO_SINK@"
    if (w.length !== 2 || !to || !light && !w.includes("volume")) return null
    if (to === "off" || to === "on") return { name: to === "off" ? "Mute" : "Unmute", note: to === "off" ? "No sound until it is turned on" : "Turns the sound on again", run: ["wpctl", "set-mute", sink, to === "off" ? "1" : "0"] }
    const step = isNaN(to), up = to === "up", n = step ? to : Math.min(100, to) + "%", note = !step ? "Sets it" : "A little " + (light ? up ? "brighter" : "darker" : up ? "louder" : "quieter")
    return { name: (light ? "Brightness " : "Volume ") + n, note, run: light ? ["/usr/lib/astrid/light", n] : to === "down" ? ["wpctl", "set-volume", sink, "10%-"] : ["sh", "-c", 'wpctl set-mute "$0" 0; exec wpctl set-volume -l 1.0 "$0" "$1"', sink, up ? "10%+" : n] }
}

// A timer without Astrid: "12 minutes pasta", "timer 5 min", "twelve minutes for the pasta". { minutes, name }, or null when it is about something else
var ones = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" "), tens = "twenty thirty forty fifty sixty".split(" ")
function timer(text) {
    const amount = new RegExp("^(\\d+(?:\\.\\d+)?|half an|an?|(?:(" + tens.join("|") + ")[ -]?)?(" + ones.join("|") + ")?)[ -]?(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)?\\b,?(?: and\\b)? *", "i")
    // How long it is at the beginning of t, and what follows. Letters alone, and a number without a unit, count only next to the word timer
    const long = (t, said) => {
        let sum = 0, m
        while ((m = t.match(amount)) && m[1] && (m[4] ? m[4].length > 1 || said : said && !sum && m[0].length === t.length)) {
            const n = /^\d/.test(m[1]) ? Number(m[1]) : /^half/i.test(m[1]) ? 0.5 : /^an?$/i.test(m[1]) ? 1 : 20 * !!m[2] + 10 * tens.indexOf((m[2] || "twenty").toLowerCase()) + ones.indexOf((m[3] || "").toLowerCase()) + 1
            sum += n * (/^h/i.test(m[4]) ? 60 : /^s/i.test(m[4]) ? 1 / 60 : 1); t = t.slice(m[0].length)
        }
        return sum && [sum, t]
    }
    // What it is for: some words after "for", at most two without it. "12 minutes past noon" or "5 minutes ago" is no timer
    const what = t => { const m = t.match(/^(?:(for|called|named) )?(?:(?:the|my|an?|some) )?(.*)$/i), n = m[2].split(" "); return n.length > (m[1] ? 4 : 2) || !m[1] && /^(past|to|after|before|till|until|of|in|on|at|from|ago|late|later|left|early|each|per|is|are|or)$/i.test(n[0]) ? null : m[2] }
    const t = flat(text).replace(/[.!]+$/, ""), said = t.match(/^(?:(?:set|start|make)(?: me)? )?(?:(?:the|an?) )?(?:(.*) )?timer\b:?( (?:for|of)\b)? *(.*)$/i)
    let got = null, name
    if (!said) { got = long(t, false); name = got && what(got[1]) }
    else if (got = long(said[3], true)) name = got[1] ? what(got[1]) : said[1] || ""
    else if (got = long(said[1] || "", true)) name = !said[3] ? got[1] : said[2] ? what("for " + said[3]) : null
    if (!got || name === null || got[0] > 1440 || name.split(" ").length > 4) return null
    return { minutes: Math.round(got[0] * 60) / 60, name: name ? name[0].toUpperCase() + name.slice(1, 60) : "Timer" }
}
function span(minutes) { const s = Math.round(minutes * 60), n = (v, w) => v ? v + " " + w + (v === 1 ? "" : "s") : ""; return [n(Math.floor(s / 3600), "hour"), n(Math.floor(s / 60) % 60, "minute"), n(s % 60, "second")].filter(Boolean).join(" ") }
