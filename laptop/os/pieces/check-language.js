// The test of shell/language.js, the same in Node and in Qt's engine: `check-language` runs it in both.
// L = language.js, T = the tables, F = {good, bad, old, rows, replies: {FILE: TEXT}}, `share` of `shares` processes does its part of the long
// tests, the first one all the short ones. Qt's engine is ten times slower, so where there are shares they take every third letter and text. Gives [what went wrong], notes
function run(L, T, F, share, shares) {
    const wrong = [], notes = [], now = new Date(2026, 11, 28, 14, 14).getTime() / 1000, day = 86400
    const ok = (what, is, want) => { const a = JSON.stringify(is), b = JSON.stringify(want); if (a !== b) wrong.push(`${what}: ${a} instead of ${b}`.slice(0, 600)) }
    const yes = (what, is) => { if (!is) wrong.push(what) }
    const safe = (what, f) => { try { return f() } catch (e) { wrong.push(`${what} threw ${e} ${String(e && e.stack).split("\n")[1] || ""}`); return null } }
    const read = (t, open) => L.read(t, T, open), good = Object.assign({}, F.good, F.old, F.rows)
    const root = 'root = Card("x", [a])\n', N = 'n = Source("net", {}, 1)\n'
    const all = (p, env) => { for (const n of ["root"].concat(p.order)) { L.shown(p, n, env); L.act(p, n, env, { name: "x" }); L.press(p, n, env, null) } L.wants(p, env); L.alerts(p, env); L.back(p, T, env) }
    // What each source says in these tests
    const V = {
        time: { now }, battery: { level: 58, left: 200, state: "in use", watts: 12.44 }, cpu: { use: 12.4, temperature: 142, fan: 3200, mode: "balanced" }, memory: { used: 9.4e9, free: 22e9, total: 32e9 }, graphics: { state: "asleep", user: "", use: null, memory: null },
        disk: { used: 594e9, free: 360e9, total: 954e9 }, net: { down: 41.2e6, up: 3.1e6 }, programs: { rest: 41e6, rows: [{ name: "firefox", use: 31, memory: 1.2e9, down: 30e6, up: 1200, process: "812-5531" }, { name: "steam", use: 2, memory: 4e8, down: 2e6, up: null, process: "99-12" }] },
        reach: { ok: true, time: 12, words: "It answers" }, wifi: { name: "home", signal: 71, ok: true }, bluetooth: { rows: [], count: 0 }, sound: { volume: 40, muted: false }, media: { title: "a", artist: "b", state: "plays", position: 1, length: 4 },
        files: { rows: [{ name: "a.jpg", size: 2.4e6, changed: now - 60, taken: now - 9 * day, file: "/home/x/a.jpg" }, { name: "b.jpg", size: 1e6, changed: now, taken: null, file: "/home/x/b.jpg" }], count: 2, size: 3.4e6, first: "/home/x/a.jpg" },
        file: { text: "one\ntwo", lines: 2, changed: now, size: 8 }, table: { rows: [{ shop: "A", price: 3.5 }], count: 1 }, git: { branch: "main", changed: 3, ahead: 1, last: now }, service: { state: "runs", since: now }, log: { rows: [{ when: now, words: "hi" }], text: "a\nb" }, job: { running: true, since: now, use: 3 },
        devices: { rows: [{ name: "Phone", place: "near Harbor", at: [0, -1000, "device/phone"], when: now - 60, battery: 81 }, { name: "Tablet", place: "No place yet", at: null, when: null, battery: null }, { name: "uConsole", place: "place 12, near Harbor", at: [2000, 1000, "device/uconsole"], when: now - 2 * day, battery: 77 }], count: 3 },
        here: { place: "near Harbor", at: [0, 0, "device/laptop"], within: 3281, by: "Wi-Fi" }, heard: { rows: [{ name: "Phone, 14.1 miles", note: "near Harbor", at: [1000, 0, "drive/3"], when: now - day }], count: 1 }, camera: { device: "/dev/video0" },
        weather: { temperature: 84, rain: 10, wind: 6, words: "Clear", rows: [{ when: now + 3600, temperature: 80, rain: 10, wind: 5, words: "Clear" }, { when: now + 7200, temperature: 76, rain: 30, wind: 5, words: "Clouds" }] }, web: { value: 0.92, words: "x", rows: [{ price: 1 }] }, serial: { value: 1, words: "" }, own: { value: 4, words: "Line 12", rows: [] }
    }
    const env = (p, typed, say) => { const e = { now, typed: typed || {}, read: {} }; for (const w of L.wants(p, e)) e.read[w.key] = say ? say(w) : { v: V[w.source], at: now - 1 }; return e }

    const mine = i => i % shares === share, thin = shares > 1 ? 3 : 1
    if (share === 0) {
    // ---- the good ones pass, with exactly the marks they name; the bad ones are refused with their sentence
    for (const f in good) safe(f, () => {
        const t = good[f], p = read(t), marks = {}, want = {}
        ok(f + " faults", p.faults, []); ok(f + " is left as it is", p.text, t); yes(f + " parts", p.root === "Box" || p.order.length && p.order.every(n => p.parts[n].part))
        for (const n in p.parts) if (p.parts[n].mark) marks[n] = p.parts[n].mark
        for (const l of t.split("\n")) { const m = /^# under (\w+): (.*)$/.exec(l); if (m) want[m[1]] = m[2] }
        ok(f + " marks", Object.keys(marks).sort().map(k => k + ": " + marks[k]), Object.keys(want).sort().map(k => k + ": " + want[k]))
        all(p, env(p)); all(p, { now }); all(p, {})
    })
    for (const f in F.bad) safe(f, () => { const p = read(F.bad[f]), m = /^# says ([^:]+): (.*)$/m.exec(F.bad[f]); ok(f, p.faults[0] && p.faults[0].slice(0, 2), [m[1], m[2]]); const p2 = env(p); all(p, p2)
        if (/^(figure|control|cut|circle|secret)/.test(f)) yes(f + " is drawn", !p.order.some(n => /^(Stat|State|Progress|Trend|Slider|Field|Timer|List)$/.test(p.parts[n].part))) })
    // every part, source and action of the tables is in old/, and has its words
    const old = Object.keys(F.old).map(f => F.old[f]).join("\n")
    for (const n in T.parts) yes(`old/ has no ${n}`, new RegExp("\\b" + n + "\\(").test(old))
    for (const n in T.sources) yes(`old/ has no source ${n}`, old.includes(`Source("${n}"`))
    for (const n in T.actions) yes(`old/ has no action ${n}`, old.includes(`Do("${n}"`))
    safe("old/actions", () => { const p = read(F.old["actions.piece"]), e = env(p, { pick: "/home/x/a.txt", to: "/home/x/Music", cups: [{ when: now, cups: 2 }] }); for (const n of p.order) { const d = p.parts[n].does; if (d) yes(`no words for ${d}`, L.press(p, n, e, p.parts[n].part === "Table" ? L.shown(p, n, e).rows[0].row : null)) } })

    }
    // ---- cut at any letter: never an error, and what is taken is exactly what stands there in the end
    for (const f in good) safe(f + " cut", () => {
        const t = good[f], whole = read(t), end = {}; for (const n in whole.st) end[n] = L.print(whole.st[n])
        for (let i = share * thin; i <= t.length; i += shares * thin) for (const open of [true, false]) {
            const p = read(t.slice(0, i), open); if (i % 11 === 0) all(p, { now })
            for (const n in p.st) if (L.print(p.st[n]) !== end[n]) { wrong.push(`${f} cut at ${i}${open ? " while it is written" : ""}: ${n} = ${L.print(p.st[n])}`); return }
            if (open && p.faults.length) { wrong.push(`${f} cut at ${i} while it is written: ${p.faults[0]}`); return }
        }
    })
    if (share === 0) {
    safe("cut", () => {
        const t = F.good["network.piece"], p = read(t.slice(0, t.indexOf("trend =")), true); ok("a name not there yet", [p.order, p.parts.trend.part, p.parts.down.part, p.faults], [["now", "down", "up", "trend", "who"], "", "Stat", []])
        ok("not there yet", L.shown(p, "trend", {}).words, ""); const q = read(t.slice(0, t.indexOf("trend =")) + "trend = Trend(\"La"); yes("cut is said", q.cut); ok("what is complete works", [q.parts.down.part, L.shown(q, "trend", {}).words], ["Stat", "This part could not be made"])
    })

    // ---- the recorded replies, line by line as they come: no part is ever half, and what stands at the end is right
    const reply = f => F.replies[f].split("\n").filter(l => l).map(l => JSON.parse(l)).filter(l => l.event === "chat:delta").map(l => l.data[0].text).join("")
    safe("replies", () => {
        const fence = (f, word) => { const t = reply(f), a = t.indexOf("```" + word + "\n"); yes(f + " has a fence", a === 0); const e = t.indexOf("\n```", 3); return t.slice(word.length + 4, e < 0 ? t.length : e + 1) }
        const t = fence("reply-new.jsonl", "piece"); ok("new", read(t).faults, []); for (let i = 0; i < t.length; i = t.indexOf("\n", i) + 1 || t.length) { const p = read(t.slice(0, i), true); ok("new, so far", p.faults, []) }
        const m = L.merge(F.good["ride.piece"], fence("reply-change.jsonl", "change")); ok("change", [read(m.text).faults, m.changed.length > 0], [[], true]); const s = read(fence("reply-stops.jsonl", "piece")); yes("a reply that stops keeps what was complete", s.order.some(n => s.parts[n].part && !s.parts[n].fault))
    })

    // ---- mended without a word
    safe("mended", () => {
        const m = (from, to) => { const p = read(root + N + from + "\n"); ok("mending " + from, [p.faults, p.text.split("\n")[2]], [[], to]); ok("mended text again", read(p.text).text, p.text) }
        m("a = Stat(\u201cDown\u201d, n.down)", 'a = Stat("Down", n.down)'); m('a = Stat("Down", n.down', 'a = Stat("Down", n.down)'); m('a = Metric("Down", n.down,)', 'a = Stat("Down", n.down)')
        m('a = State("Up", n.down > 5000 && !(n.up > 5000 || n.up == 0))', 'a = State("Up", n.down > 5000 and not (n.up > 5000 or n.up == 0))'); m('a = Toggle("Lamp", true)', 'a = Choice("Lamp", ["On", "Off"], "On")'); m("a = Stat('Down', n.down)", 'a = Stat("Down", n.down)')
        const p = read('root = Card("x", [\n  a,\n  b\n])\na = Text("1")\nb = Text("2")\n'); ok("over several lines", [p.faults, p.order], [[], ["a", "b"]]); ok("over several lines, still coming", read('root = Card("x", [\n  a,\n', true).root, "")
        const q = read('root = Card("x", [Row([Stat("Down", n.down), Stat("Up", n.up)]), Text("hi")])\n' + N); ok("parts inside a list", [q.faults, q.order], [[], ["root_Row", "root_Row_Down", "root_Row_Up", "root_hi"]])
    })

    // ---- values, words and signs
    const show = (t, n, typed, say) => { const p = read(t); if (p.faults.length) wrong.push(t + " " + p.faults[0]); return L.shown(p, n, env(p, typed, say)) }
    const pick = (o, k) => k.split(" ").map(x => o[x])
    safe("values", () => {
        const G = F.good
        ok("down", pick(show(G["network.piece"], "down"), "part label figure unit old mark"), ["Stat", "Down", "41.2", "Mbit/s", 0, ""])
        const w = show(G["network.piece"], "who"); ok("who", [w.rows.map(r => r.cells), w.rows[0].id, w.rest, w.columns[1]], [[["firefox", "30 Mbit/s", "1.2 kbit/s"], ["steam", "2 Mbit/s", "\u2013"]], "812-5531", "Average of the last 5 seconds. Not known by program: 41 Mbit/s", { name: "down", title: "Down", right: true }])
        ok("each", pick(show(G["split.piece"], "each"), "figure unit mark"), ["$44.74", "", "from Bill, Tip % and People"]); ok("all", show(G["split.piece"], "all").words, "$223.68 with the tip")
        ok("each of 7", show(G["split.piece"], "each", { people: 7 }).figure, "$31.95"); ok("nobody", show(G["split.piece"], "each", { people: 0 }).silent, "it would divide by 0"); ok("emptied", show(G["split.piece"], "each", { people: null }).need, "Type a number")
        ok("no folder", pick(show(G["photos.piece"], "now"), "need words"), ["Choose a folder", ""]); ok("photos", show(G["photos.piece"], "now", { from: "/home/x" }).words, "2 photos, 3.4 MB")
        const f = show(G["ride.piece"], "fine"); ok("ride", [f.on, f.words], [true, "Fine to ride"]); ok("rain", show(G["ride.piece"], "rain").rows, [{ name: "3:14 PM", value: 10, words: "10%" }, { name: "4:14 PM", value: 30, words: "30%" }])
        ok("euros have no dollar sign", show(G["rate.piece"], "is").figure, "92"); ok("volume", pick(show(G["controls.piece"], "v"), "value words from to step"), [40, "40%", 0, 100, 1]); ok("volume, by hand", show(G["controls.piece"], "v", { v: 70 }).words, "70%")
        ok("power", show(G["controls.piece"], "m").value, "balanced"); ok("vacation", show(G["controls.piece"], "l").figure, "158 days"); ok("no cup is a true 0", show(G["water.piece"], "today").figure, "0")
        ok("cups", show(G["water.piece"], "today", { k: [{ when: now - day, cups: 5 }, { when: now, cups: 2 }, { when: now - 60, cups: 1 }] }).figure, "3"); ok("the newest first", show(G["water.piece"], "wrong", { k: [{ when: now - day, cups: 5 }, { when: now, cups: 2 }] }).rows.map(r => r.cells), [["2:14 PM", "2"], ["Dec 27", "5"]])
        ok("the answer in words", show(G["fan.piece"], "say").words, "firefox works the most, 31% of the processor"); const c = show(G["fan.piece"], "chip"); ok("one field asleep", [c.words, c.silent], ["NVIDIA chip: asleep ", ""])
        ok("a field with its own reason", show(root + 'g = Source("graphics")\na = Stat("In use", g.use)\n', "a", {}, () => ({ v: { use: { silent: "It is asleep" } }, at: now })).silent, "It is asleep")
        ok("over the limit", (o => [o.rows.length, o.more])(show(G["network.piece"], "who", {}, w => ({ at: now, v: { down: 1, up: 1, rows: Array.from({ length: 1404 }, (_, i) => ({ name: "p" + i })) } }))), [200, "1,204 more"])
        const figure = (x, v) => { const o = show(root + 'n = Source("net")\nb = Source("battery")\n' + `a = Text("{${x}}")\n`, "a", {}, () => ({ at: now, v })); return o.words || o.silent }
        for (const [x, v, w] of [["n.down / 8000000", { down: 41.2e6 }, "5.15"], ["n.down / 8", { down: 41.2e6 }, "5,150,000"], ["n.down * 0.000001", { down: 41.2e6 }, "41.2"], ["n.down / 2", { down: 41.2e6 }, "20.6 Mbit/s"], ["b.left / 60", { left: 210 }, "3.5"], ["b.left / 2", { left: 210 }, "1 h 45 min"], ["b.level / 100", { level: 58 }, "0.58"], ["b.watts * 24", { watts: 12 }, "288"], ["8 * b.left", { left: 12 }, "1 h 36 min"]]) ok("another unit: " + x, figure(x, v), w)
        ok("a long list", (o => [o.rows.length, o.more])(show(G["store.piece"], "items", { items: Array.from({ length: 1404 }, (_, i) => ({ words: "w" + i })) })), [200, "1,204 more"])
        const t = { t: { minutes: 12, until: now + 300 } }; ok("a timer runs", pick(show(G["pasta.piece"], "t", t), "figure running until words"), ["5:00", true, now + 300, "Rings at 2:19 PM"]); ok("a timer rang", pick(show(G["pasta.piece"], "t", { t: { minutes: 12, until: now - 60 } }), "figure running words"), ["0:00", false, "Rang at 2:13 PM"]); ok("a timer waits", show(G["pasta.piece"], "t").figure, "12:00")
        ok("hours", pick(show(G["hours.piece"], "h", { h: { since: now - 4325, spans: [[now - 2 * day, now - 2 * day + 7200]] } }), "running figure today week"), [true, "1:12:05", "1 h 12 min", "1 h 12 min"]); ok("hours, stopped", pick(show(G["hours.piece"], "h", { h: { since: 0, spans: [[now - 4325, now]] } }), "running figure"), [false, "1 h 12 min"])
    })
    safe("the map", () => {
        const t = F.good["where.piece"], p = read(t), e = env(p), m = L.shown(p, "m", e); ok("only what has a place", m.rows.map(r => [r.name, r.words, r.at]), [["Phone", "near Harbor, 2:13 PM", [0, -1000]], ["uConsole", "place 12, near Harbor, Dec 26", [2000, 1000]]]); ok("how many", m.words, "2 on the map")
        ok("a press opens the very one", [L.act(p, "m", e, m.rows[1].row), L.press(p, "m", e, m.rows[1].row), L.act(p, "m", e, { at: "40.7, -74.0" }).no], [{ action: "world.show", args: { at: [2000, 1000, "device/uconsole"] }, typed: {} }, "Show it in the world", "Choose one of them"])
        ok("nothing there", L.shown(p, "m", env(p, {}, () => ({ at: now, v: { rows: [], count: 0 } }))).words, "Nothing on the map"); ok("many", (o => [o.rows.length, o.more])(show(root + 'd = Source("heard", {what: "loud"})\na = Map(d.rows)\n', "a", {}, () => ({ at: now, v: { more: 100, rows: Array.from({ length: 500 }, (_, i) => ({ name: "p", at: [i, 0, "place/" + i], when: now })) } }))), [200, "400 more"])
        ok("the point of one row", L.act(read(F.old["world.piece"]), "d", env(read(F.old["world.piece"]))).args, { at: [0, 0, "device/laptop"] })
        const all = ["where.piece"].map(f => F.good[f]).concat(F.old["world.piece"]); for (const x of all) { const p = read(x), e = env(p); for (const n of ["root"].concat(p.order)) { const o = JSON.parse(JSON.stringify(L.shown(p, n, e))); for (const r of o.rows || []) { delete r.at; delete r.row } yes(`${n} says where`, !/1000|"at"/.test(JSON.stringify(o))) } yes("the back says where", !/-?1000/.test(JSON.stringify(L.back(p, T, e)))) }
    })
    safe("a point becomes neither words nor an address", () => {
        for (const x of ["Text(\"{h.at}\")", "Text(\"{d.rows}\")", "Text(\"{@First(d.rows, \\\"at\\\")}\")", "Text(\"{h.at[0]}\")", "Stat(\"x\", @Max(d.rows, \"at\"))", "Stat(\"x\", @Round(h.at, 1))", "State(\"x\", h.at > 3)", "Stat(\"x\", h.at - h.at)", "Lines(h.at)", "Picture(h.at)", "Time(\"x\", h.at)", "Chart(d.rows, \"at\", \"battery\")", "Table([{x: h.at}], [\"x\"])",
            "Field(\"x\", \"text\", h.at)", "Alert(\"x\", h.at, \"above\", 3)", "Link(\"x\", h.at)", "Link(\"x\", \"https://example.org/{h.at}\")", "Map(d.rows, h.at)", "Camera(\"x\", h.at)", "Button(\"x\", Do(\"ask\", {words: h.at}))", "Button(\"x\", Do(\"web.open\", {link: h.at}))", "Table(d.rows, [\"name\"], Do(\"copy\", {value: row.at}))",
            "Button(\"x\", Do(\"table.save\", {rows: [{x: h.at}], name: \"m\"}))", "Button(\"x\", Do(\"world.show\", {at: d.rows}))", "Button(\"x\", Do(\"world.show\", {at: h.within}))"]) yes("it takes " + x, read(root + 'h = Source("here")\nd = Source("devices")\na = ' + x + "\n").faults.some(f => f[0] === "a"))
        const p = read(root + 'h = Source("here")\na = Button("x", Do("ask", {words: "where {h.at}"}))\n'); ok("a written argument is sent as it stands", L.act(p, "a", env(p)).args, { words: "where {h.at}" })
    })
    safe("the camera", () => {
        const t = F.good["desk.piece"], p = read(t), w = L.wants(p, { now }), at = (say, k) => L.shown(p, "c", { now, read: { [k || w[0].key]: say } }); ok("is asked for", w, [{ key: "camera{} Am I ready", source: "camera", args: {}, typed: {}, every: 0, of: "c" }]); ok("on", pick(at({ at: now - 9, v: { device: "/dev/video0" } }), "device need wait"), ["/dev/video0", "", false])
        ok("rests", pick(at({ at: now, silent: "The camera rests while Phone is here" }), "device need"), ["", "The camera rests while Phone is here"]); ok("a word of long ago is none", pick(at({ at: now - 31, v: { device: "/dev/video0" } }), "device wait"), ["", true]); ok("the yes of another piece is none", at({ at: now, v: { device: "/dev/video0" } }, "camera{} Other").device, "")
        ok("the foot says it", L.shown(p, "root", { now }).foot, "The camera, only in the middle"); ok("no source of that name", read(root + 's = Source("camera")\na = Stat("x", s.device)\n').faults.length > 0, true)
    })
    safe("say", () => { for (const [v, u, t] of [[41.2e6, "bit/s", "41.2 Mbit/s"], [0, "bit/s", "0 kbit/s"], [999.6e6, "bit/s", "1 Gbit/s"], [1.2e9, "byte", "1.2 GB"], [512, "byte", "512 bytes"], [84.4, "°F", "84°F"], [44.744, "$", "$44.74"], [-5, "$", "-$5.00"], [1234567.5, "$", "$1,234,567.50"], [now, "time", "2:14 PM"], [new Date(2026, 5, 5).getTime() / 1000, "time", "Jun 5"], [new Date(2027, 5, 5).getTime() / 1000, "time", "Jun 5, 2027"], [now + 12 * 3600, "time", "2:14 AM"], [200, "min", "3 h 20 min"], [45, "min", "45 min"], [120, "min", "2 h"], [4321, "min", "3 days"], [1204, "", "1,204"], [0.3333, "", "0.333"], [0.4, "%", "0.4%"], [true, "", "Yes"], [1e15, "", "1,000,000,000,000,000"], [null, "%", "–"], [{ a: 1 }, "", "–"], ["a\u200bb\nc", "", "ab c"]]) ok("say " + v + " " + u, L.say(v, u, now), t) })

    // ---- taken away: no figure, no 0, no sum, in no part
    for (const f in good) for (const [what, say, field, want] of [["silent", () => ({ silent: "Wi-Fi is off", at: now }), "silent", "Wi-Fi is off"], ["asks", () => ({ silent: "Waits for your yes: api.example.org", at: now }), "need", "Waits for your yes: api.example.org"], ["late", () => undefined, "wait", true], ["empty", () => ({ v: {}, at: now }), "silent", "it does not say"], ["null", w => ({ at: now, v: null }), "silent", "it does not say"]]) safe(f + " " + what, () => {
        const p = read(good[f]), e = env(p, {}, say)
        for (const n of p.order) { const P = p.parts[n], o = L.shown(p, n, e); if (!/^(Stat|State|Progress|Trend|Chart|Table|Text|Lines|Picture)$/.test(P.part) || P.mark || !JSON.stringify(P.args, (k, v) => k === "src" ? undefined : v).includes('"path":["')) continue
            const ref = JSON.stringify(P.args, (k, v) => k === "src" ? undefined : v).match(/"k":"ref"[^}]*"n":"(\w+)"/); if (!ref || p.controls[ref[1]] || p.keeps[ref[1]]) continue
            ok(`${f} ${n} ${what}`, [o[field], o.figure === undefined ? "–" : o.figure, o.on === undefined ? null : o.on, (o.rows || []).length, o.words], [want, "–", null, 0, ""]) }
    })
    safe("old", () => { const p = read(F.good["network.piece"]), e = env(p); for (const k in e.read) e.read[k].at = now - 720; ok("12 minutes old", [L.shown(p, "down", e).old, L.shown(p, "down", e).figure], [720, "41.2"]); for (const k in e.read) e.read[k].at = now - 5; ok("5 s old", [L.shown(p, "down", e).old, L.shown(p, "down", Object.assign({ pace: 5 }, e)).old, L.shown(p, "who", e).old], [5, 0, 0]) })
    safe("known in part", () => { ok("rain decides alone", show(F.good["ride.piece"], "fine", {}, () => ({ at: now, v: { rain: 90 } })).on, false); ok("wind is missing", pick(show(F.good["ride.piece"], "fine", {}, () => ({ at: now, v: { rain: 10 } })), "on silent"), [null, "it does not say"]) })

    // ---- a source gives the first rows of many: no figure over them all, but how many there are and the end that they are sorted from
    safe("not all rows", () => {
        const f = (x, v) => { const o = show(root + 'f = Source("files", {in: "~/a", sort: "large"})\n' + `a = Stat("It", ${x})\n`, "a", {}, () => ({ at: now, v })); return o.silent || o.figure + " " + o.unit }, cut = { more: 998, rows: [{ name: "a", size: 9e6, changed: now }, { name: "b", size: 4e6, changed: now - day }] }
        ok("rows that are cut", ['@Count(f.rows)', '@Max(f.rows, "size")', '@Sum(f.rows, "size")', '@Avg(f.rows, "size")', '@Min(f.rows, "size")', '@Last(f.rows, "size")', '@First(f.rows, "size")', '@Count(@Today(f.rows, "changed"))'].map(x => f(x, cut)), ["1,000 ", "9 MB"].concat(Array(4).fill("only 2 of 1,000 rows are here"), "9 MB", "not all rows are here"))
        ok("all rows are here", ['@Count(f.rows)', '@Sum(f.rows, "size")', '@Count(@Today(f.rows, "changed"))'].map(x => f(x, { rows: cut.rows })), ["2 ", "13 MB", "1 "]); ok("not sorted by it", f('@Max(f.rows, "size")', { more: 1, rows: cut.rows.slice().reverse() }), "only 2 of 3 rows are here")
        const t = (x, rows) => { const o = show(root + 't = Source("table", {file: "~/a.csv"})\n' + `a = Stat("It", ${x})\n`, "a", {}, () => ({ at: now, v: { rows, count: rows.length } })); return o.silent || o.figure }, rows = [{ amount: 10 }, { amount: "1.250,00" }, { amount: 5 }]
        for (const x of ["Sum", "Avg", "Min", "Max"]) ok(`@${x} over a cell that is no number`, t(`@${x}(t.rows, "amount")`, rows), "1 of 3 rows have no number under Amount"); ok("no such column", t('@Max(t.rows, "amout")', rows), "no column amout")
        ok("the table says how many more", show(root + 't = Source("table", {file: "~/a.csv"})\na = Table(t.rows, ["a"])\n', "a", {}, () => ({ at: now, v: { more: 1000, rows: Array.from({ length: 2000 }, (_, i) => ({ a: i })) } })).more, "2,800 more")
    })
    safe("marks", () => { for (const [t, m] of [["You owe \u20ac50", 1], ["Balance 4200 USD", 1], ["You owe 4,200 dollars", 1], ["45 \u20ac", 1], ["Your battery lasts 12 minutes", 1], ["Stretch every 30 minutes", 0], ["Two eggs, 3 bowls", 0], ["5 km", 1], ["Chapter 5", 0]]) ok("the mark under " + t, show(root + `a = Text("${t}")\n`, "a").mark, m ? "not measured" : ""); ok("a name with a length of time is none", show(root + N + 'a = Trend("Down, last 5 minutes", n.down, 5)\n', "a").mark, "") })
    safe("where it goes", () => { const r = read(F.good["rate.piece"]); ok("a Choice in an address", [L.shown(r, "to", { now }).goes, L.shown(r, "much", { now }).goes], ["Goes to api.example.org", ""]); ok("what a chosen folder is for", L.shown(read(F.good["photos.piece"]), "from", { now }).holds, "picture")
        const T_ = show(F.good["network.piece"], "trend"); ok("the pace of a line", T_.pace, 1) })
    safe("secrets", () => { for (const w of ["Login", "Sign in again", "Your sign-in word", "Recovery words", "Seed", "12 words", "senha", "Clave", "\u043f\u0430\u0440\u043e\u043b\u044c", "\u5bc6\u7801", "\u30d1\u30b9\u30ef\u30fc\u30c9", "\ube44\ubc00\ubc88\ud638", "\u0643\u0644\u0645\u0629 \u0627\u0644\u0633\u0631", "Token", "pwd", "What you type to unlock", "Long number on your card", "P4ssword"]) yes(w + " is asked for", read(root + `a = Field(${JSON.stringify(w)}, "text")\n`).faults.length)
        for (const w of ["Seeds to buy", "Tokens used today", "Number of cards", "Word of the day", "Postal code of the shop", "Blogging hours", "Signs", "Keys to cut", "Passengers"]) ok(w, read(root + `a = Field(${JSON.stringify(w)}, "text")\n`).faults, []) })

    // ---- what is asked and what is ordered
    const p1 = read(F.good["photos.piece"]), e1 = env(p1, { from: "/home/x/Pictures" }), press = (t, n, typed, row) => { const p = read(t), e = env(p, typed); return L.act(p, n, e, row === undefined ? null : L.shown(p, n, e).rows[row].row) }
    safe("orders", () => {
        ok("wants nothing yet", L.wants(p1, { now }), []); ok("wants", L.wants(p1, e1).map(w => [w.key, w.args, w.typed, w.every, w.of]), [['files{"in":"/home/x/Pictures","kind":"picture","sort":"new"}', { in: "/home/x/Pictures", kind: "picture", sort: "new" }, {}, 0, "f"]])
        ok("copies", L.act(p1, "go", e1), { action: "pictures.copy", args: { files: ["/home/x/a.jpg", "/home/x/b.jpg"], side: "1600", name: "date" }, typed: {} }); ok("copies in words", pick(L.shown(p1, "go", e1), "press words kind"), ["Make 2 small copies", "Writes 2 copies into Pictures/Photos for mail. The originals stay.", "told"]); ok("no folder, no copies", L.act(p1, "go", { now }), { no: "Choose a folder" })
        ok("close", press(F.good["network.piece"], "who", {}, 0), { action: "program.end", args: { process: "812-5531" }, typed: {} }); ok("close, no row", press(F.good["network.piece"], "who", {}), { no: "Choose a row" })
        ok("volume", press(F.good["controls.piece"], "v", { v: 70 }), { action: "sound.volume", args: { to: 70 }, typed: { v: 70 } }); ok("one cup", press(F.good["water.piece"], "add"), { action: "keep.add", args: { keep: "k", row: { cups: 1 } }, typed: {} }); ok("take out", press(F.good["water.piece"], "wrong", { k: [{ when: now, cups: 2, id: 7 }] }, 0), { action: "keep.remove", args: { keep: "k", row: { when: now, cups: 2, id: 7 } }, typed: {} })
        ok("start", press(F.old["actions.piece"], "k"), { action: "timer.start", args: { timer: "cook" }, typed: { cook: 10 } }); ok("a box", L.act(read(F.good["black.piece"]), "root", { now }, null, "save"), { action: "picture.save", args: { name: "Blacked out" }, typed: {} }); ok("a box, another word", L.act(read(F.good["black.piece"]), "root", { now }, null, "constructor"), { no: "It does nothing" })
        const l = read('root = Card("x", [q, a])\nq = Field("Look for", "text")\na = Link("Look it up", "https://example.org/find?q={q}")\n'); ok("a link", L.act(l, "a", { now, typed: { q: "a&b/../" } }), { action: "web.open", args: { link: "https://example.org/find?q={q}" }, typed: { q: "a&b/../" } }); ok("a link that waits", L.act(l, "a", { now }), { no: "Type something" })
        const r = read(F.good["rate.piece"]); ok("an address", L.wants(r, { now, typed: { to: "GBP" } }).map(w => [w.args.address, w.typed]), [["https://api.example.org/latest?to={to}", { to: "GBP" }]]); ok("not an option", L.wants(r, { now, typed: { to: "x&y" } })[0].typed, { to: "EUR" })
        ok("an alert", L.alerts(read(F.good["download.piece"]), { now }), [{ words: "The download is done", source: "files", args: { in: "~/Downloads", kind: "unfinished" }, field: "count", is: "below", than: 1 }])
        const b = L.back(read(F.good["split.piece"]), T, { now })[0]; ok("the back", [b.says, b.source, b.sum], ["Each pays", "from Bill, Tip % and People", "sum / people; sum = bill * (1 + tip / 100)"])
        ok("the foot", ["site", "fan", "pasta"].map(n => L.shown(read(F.good[n + ".piece"]), "root", { now }).foot), ["The router, the internet, the site, every 10 seconds", "The processor, every 2 seconds. Programs of this computer, every 5 seconds. 1 more", "This piece reads nothing"])
        ok("the back of a chart", L.back(read(F.good["ride.piece"]), T, { now }).filter(b => b.says === "When, Rain").map(b => [b.source, b.every, b.sum]), [["weather.gov", "every 30 minutes", ""]])
        ok("the back of an Alert", L.back(read(root + 'a = Stat("Down", n.down)\n' + N + 'l = Alert("The network is slow", n.down, "below", 5000000)\n'), T, { now }).map(b => [b.says, b.sum]), [["Down", ""], ["The network is slow", "Down below 5 Mbit/s"]])
        // after five it is the one of tomorrow, and the title of the card can not know that. The words around a time say it too, and not of one that is over
        const t = (h, m = 0) => new Date(2026, 11, 28, h, m).getTime() / 1000, ride = h => L.shown(read(F.good["ride.piece"]), "root", { now: t(h) }).foot; ok("whose five", [ride(9), ride(22), ride(24)], ["weather.gov, every 30 minutes", "weather.gov for tomorrow, 5:00 PM, every 30 minutes", "weather.gov, every 30 minutes"])
        const sun = read('root = Card("From", [a, b, c, d])\nw = Source("weather", {})\nx = @First(w.rows, "when")\na = Text("From {x}")\nb = Stat("From", x)\nc = Time("Up", x, "clock")\nd = Time("To go", x, "left")\n'); ok("the words pass", sun.faults, [])
        const says = (h, at, sun_ = sun) => { const e = env(sun_, {}, () => ({ at: t(h), v: { rows: [{ when: t(at), temperature: 60, rain: 0, wind: 1, words: "Clear" }] } })); e.now = t(h); return [L.shown(sun_, "a", e).words, ...["b", "c", "d"].map(n => L.shown(sun_, n, e).label)] }
        ok("tomorrow in words", [says(9, 17), says(22, 30), says(17, 9), says(9, 24 + 17)], [["From 5:00 PM", "From", "Up", "To go"], ["From 6:00 AM tomorrow", "Tomorrow", "Up, tomorrow", "To go"], ["From 9:00 AM", "From", "Up", "To go"], ["From Dec 29", "From", "Up", "To go"]])
        ok("tomorrow only once", says(22, 30, read('root = Card("Weather", [a, b, c, d])\nw = Source("weather", {})\nx = @First(w.rows, "when")\na = Text("Tomorrow it is clear from {x}")\nb = Stat("Sunrise tomorrow", x)\nc = Time("Up tomorrow", x, "clock")\nd = Time("To go", x, "left")\n')), ["Tomorrow it is clear from 6:00 AM", "Sunrise tomorrow", "Up tomorrow", "To go"])
        const five = L.wants(read(F.good["ride.piece"]), { now })[0].args.at; ok("17:00 is the next one", [five, L.wants(read(F.good["ride.piece"]), { now: five + 1 })[0].args.at], [new Date(2026, 11, 28, 17).getTime() / 1000, new Date(2026, 11, 29, 17).getTime() / 1000])
    })

    // ---- readings that look like something else
    safe("inside", () => { for (const h of ["localhost", "LOCALHOST", "localhost.", "a.localhost", "127.0.0.1", "127.1", "2130706433", "0x7f.0.0.1", "0177.0.0.1", "[::1]", "[fe80::1]", "0.0.0.0", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.100.100.100", "8.8.8.8", "router", "nas.local", "nas.lan", "nas.home.arpa", "box.internal", "x.ts.net", "me@example.org", "me:x@example.org", "example.org:8080", "example.org%2f", "", "a..b", "\\u0065xample", "exa mple.org", "example.org\\\\@x"]) for (const t of [`w = Source("web", {address: "https://${h}/x", pick: "a"})\na = Stat("x", w.value)`, `a = Link("x", "https://${h}/x")`, `a = Button("x", Do("web.open", {link: "https://${h}"}))`]) yes(`https://${h} is let in`, read(root + t + "\n").faults.length)
        for (const u of ["http://example.org", "file:///etc/passwd", "javascript:alert(1)", "https:/example.org", "https:example.org", "//example.org", "data:text/html,x", " https://example.org"]) yes(u + " is let in", read(root + `a = Link("x", "${u}")\n`).faults.length); ok("a good one", read(root + 'a = Link("x", "https://example.org/a?b=c#d")\n').faults, []) })
    safe("shapes", () => {
        const p = read('root = Card("x", [a, b, c, d, e])\nf = Source("file", {file: "~/a.txt"})\nw = Source("web", {address: "https://a.example.org/", pick: "x"})\na = Text("{f.text}")\nb = Stat("Now", w.value)\nc = Table(w.rows, ["name", "constructor"])\nd = Stat("Words", w.words)\ne = Text(f.text)\n'); ok("shapes pass", p.faults, [])
        const a = p.parts.b.args.value, looks = [{ part: "Button", action: { name: "file.trash" } }, { k: "call", n: "Do", v: [] }, a, { wait: true }, { silent: "x", need: "y" }, { ask: "Allow?" }, ["a"], "{w.value} {n.down}", "<b>x</b>", { __proto__: null, toString: 1 }]
        for (const x of looks) { const e = env(p, {}, () => ({ at: now, v: { text: x, value: x, words: x, rows: [x, { name: x, constructor: x }, null, 5] } })); all(p, e)
            const s = p.order.map(n => L.shown(p, n, e)); yes("a shape became a figure", s[1].figure === "–"); yes("a shape was filled in", !/41|undefined|object/.test(s[0].words + s[4].words)); yes("a shape asks", s.every(o => !o.need && !o.press && !o.wait)); if (typeof x === "string") ok("text stays as it is", [s[0].words, s[3].figure, s[4].words], [x, x, x]) }
        ok("data is no node", L.value(p, { k: "lit", v: 5 }, {}), { silent: "it can not be read" }); const e = { now, typed: JSON.parse('{"__proto__": 5, "constructor": 1}'), read: JSON.parse('{"__proto__": {"v": 1}}') }; all(p, e); ok("nothing was read", L.shown(p, "b", e).wait, true)
        const q = read('root = Card("x", [' + ["toString", "valueOf", "hasOwnProperty"].join() + "])\n"); ok("names of every object", q.faults.length, 3)
    })

    // ---- changes
    safe("changes", () => {
        const split = F.good["split.piece"].replace(/^#.*\n/gm, ""), M = L.merge
        const m = M(split, 'bill = Field("Bill", "money", 200)\n'); ok("one line", [m.changed, m.text], [["bill"], split.replace("186.4", "200").replace("200,", "200,").replace("2000", "200")])
        const w = M('root = Card("x", [a])\na = Text("1")\nold = Text("2")\nd = Alert("Hot", c.temperature, "above", 200)\nc = Source("cpu")\n', 'root = Card("x", [a, b, u])\nb = Stat("Down", n.down)\nn = Source("net", {}, 1)\nu = Stat("Up", n.up)\n')
        ok("a source right before its first use, an Alert stays, what nothing reaches goes", w.text, 'root = Card("x", [a, b, u])\na = Text("1")\nc = Source("cpu")\nd = Alert("Hot", c.temperature, "above", 200)\nn = Source("net", {}, 1)\nb = Stat("Down", n.down)\nu = Stat("Up", n.up)\n')
        ok("null takes away", M(split, 'root = Card("Split the bill", [each, bill, people])\ntip = null\nsum = bill\nall = null\n').text.includes("tip"), false); const n = read(M(split, 'b = Text("new")\n').text); ok("a part that nobody listed is said", n.faults[0].slice(0, 2), ["b", "it does not stand in the card, add it to a list"])
        ok("still coming", M(split, 'bill = Field("Bill", "money", 2').changed, []); ok("a page stays, a page comes", [M(F.good["black.piece"], 'root = Box("Black", {picture: p.first})\n').text.includes("<canvas>"), M(split, 'root = Box("Black")\n--- page\n<b>1</b>\n').changed], [true, ["root", "page"]])
        const black = F.good["black.piece"], bar = ' g.fillStyle="#8b0000";\n', whole = "a page or a script is sent whole: its line --- page, then all of it. Nothing has changed"
        ok("a line out of a page changes nothing, and that is said", [bar, 'cur = null\n', 'n = 5\n'].map(x => { const c = M(black, x); return [c.text === M(black, "").text, ...c.lost.map(f => f.slice(0, 2))] }), [0, 1, 2].map(() => [true, ["page", whole]]))
        ok("nor does a line without a name", [M(split, 'Stat("With tip", 1)\n').lost, M(split, '# six now\n\npeople = Field("People", "number", 6)\n').lost, M(black, 'root = Box("Black", {picture: p.first})\n').lost, M(black, black.slice(black.indexOf("--- page"))).lost], [[["line 1", "a line has to be name = something", 1]], [], [], []])
        const meets = (t, c, typed) => L.meets(t, c, typed, T)
        ok("typed 7, then the bill", meets(split, 'bill = Field("Bill", "money", 200)\n', { people: 7, bill: 90.5 }), { people: 7 }); ok("make it six", meets(split, 'people = Field("People", "number", 6)\n', { people: 7, bill: 90.5 }), { bill: 90.5 }); ok("another name, the same start", meets(split, 'people = Field("Friends", "number", 7)\n', { people: 7 }), { people: 7 })
        const store = F.good["store.piece"], had = { items: [{ words: "milk", done: true }, { words: "eggs", done: false }, { words: "coffee", done: false }] }
        ok("add bread", meets(store, 'items = List("To buy", ["eggs", "coffee", "bread"])\n', had).items, had.items.concat([{ words: "bread", done: false }])); ok("the eggs are there", meets(store, 'items = List("To buy", ["coffee"])\n', had).items.map(x => x.done), [true, true, false])
        ok("12 to 15 minutes", meets(F.good["pasta.piece"], 't = Timer("Pasta", 15)\n', { t: { minutes: 12, until: now + 300 } }).t, { minutes: 15, until: now + 480 })
        const inner = 'root = Card("x", [Row([Field("People", "number", 5), Text("a")])])\n'; ok("a field inside a list keeps what was typed", meets(inner, inner.replace(`"a"`, `"b"`), { root_Row_People: 7 }), { root_Row_People: 7 }); ok("until she writes another", meets(inner, inner.replace("5", "6"), { root_Row_People: 7 }), {})
    })

    }
    // ---- hostile: bounded time, bounded size
    const rep = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join("\n") + "\n", names_ = (n, x) => Array.from({ length: n }, (_, i) => x + i).join()
    const huge = {
        doubled: root + rep(30, i => `${i ? "b" + i : "a"} = Row([b${i + 1}, b${i + 1}])`) + 'b30 = Text("x")\n', chain: root + 'a = Stat("X", s0)\n' + N + rep(290, i => i < 289 ? `s${i} = s${i + 1} * 2` : `s${i} = n.down`), "chain, last first": `root = Card("x", [${names_(140, "a")}])\n` + N + rep(140, i => `a${i} = Stat("X", s${139 - i})`) + rep(140, i => i < 139 ? `s${i} = s${i + 1} * 2` : `s${i} = n.down`), "chain of deep ones": `root = Card("x", [${names_(145, "a")}])\n` + N + rep(145, i => `a${i} = Stat("X", s${144 - i})`) + rep(145, i => i < 144 ? `s${i} = ${"-".repeat(50)}s${i + 1}` : `s${i} = n.down`),
        tables: `root = Card("x", [${names_(290, "a")}])\np = Source("programs", {by: "net"})\n` + rep(290, i => `a${i} = Table(p.rows, ["name", "use", "memory", "down", "up"])`), brackets: root + "a = " + "(".repeat(20000) + "\n", minus: root + "a = " + "-".repeat(20000) + "5\n", not: root + "a = " + "not ".repeat(7000) + "true\n", question: root + "a = " + "n ? ".repeat(7000) + "\n", plus: root + N + "a = Stat(\"x\", " + "n.down + ".repeat(3000) + "n.up)\n", nodes: root + "a = Text(\"x\")\nb = [" + "1,".repeat(12000) + "1]\n",
        lines: rep(400, i => `a${i} = 1`), letters: root + 'a = Text("' + "x".repeat(40000) + '")\n', opened: root + rep(15000, () => "("), sums: root + 'p = Source("programs", {by: "net"})\na = Text("' + '{@Sum(p.rows, \\"use\\")}'.repeat(1200) + '")\n', fills: root + 'f = Source("file", {file: "~/a"})\na = Text("' + "{f.text}".repeat(3000) + '")\n', numbers: root + 'a = Text("' + "1".repeat(31000) + '")\n', braces: root + 'a = Stat("' + "{a".repeat(15000) + '", 1)\n', quotes: root + 'a = "'.repeat(5000), heads: "--- x\n".repeat(5000), marks: root + 'a = Field("' + "p ".repeat(15000) + '", "text")\n', dots: root + 'a = Link("x", "https://' + "a.".repeat(15000) + '")\n', dashes: root + 'a = Link("x", "https://' + "a-".repeat(15000) + '")\n', page: 'root = Box("x")\n--- page\n' + "<b>--- x\n".repeat(60000), values: root + "a = Text(\"x\")\n" + "a".repeat(30000) + " = 1\n"
    }
    let slow = 0, who = ""
    Object.keys(huge).filter((_, i) => mine(i)).forEach(h => safe(h, () => {
        const t = Date.now(), p = read(huge[h]); read(huge[h], true); const e = env(p, {}, w => ({ at: now, v: { down: 1, up: 1, text: " ".repeat(3e5), rows: Array.from({ length: 3000 }, (_, i) => ({ name: "p" + i, use: i, process: i + "-1" })) } })); all(p, e); L.merge(huge[h], huge[h])
        const ms = Date.now() - t; if (ms > slow) { slow = ms; who = h } yes(`${h} took ${ms} ms`, ms < 4000); if (/minus|not|deep|chain$/.test(h)) yes(`${h} is not said to be too deep: ${p.faults}`, /nested too deep/.test(p.faults)); yes(`${h} is without a fault`, p.faults.length || /tables|sums|fills|numbers|heads|quotes|marks|values|chain, last first/.test(h)); let n = 0; for (const x of p.order) n += (L.shown(p, x, e).rows || []).length; yes(`${h} draws ${n} rows`, n <= 200)
    }))
    notes.push(`the slowest hostile text, ${who}: ${slow} ms`)
    if (share === 0) safe("reads", () => { for (const t of [null, undefined, 5, {}, [], "\u0000", "=", "a =", "= a", "root", "root =", "root = Card", "root = Card(", 'root = Card("x"', "\n\n", "--- page", "--- page\n", "a = b = c", "a == b", '"']) for (const o of [true, false]) { all(read(t, o), {}); L.merge(t, t); L.meets(t, t, {}, T) } })

    // ---- texts broken at random, with readings and typed things that make no sense: still no error
    safe("random", () => {
        let seed = 7 + share * 99999989; const r = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n) }, bits = ["(", ")", "[", "]", "{", "}", ",", "\"", "@", " ", "\n", "row", "root", "null", "n.down", "0", "-", "?", ":", "Do(", "constructor", "\u201d", "--- page\n", "= "], any = [null, 0, "x", -1e300, [], [null], [{}], {}, true, { v: null }, "17:00", [{ words: 5 }], { until: "x" }]
        const texts = Object.keys(good).map(k => good[k])
        for (let i = 0; i < 6000 / shares / thin; i++) {
            let t = texts[r(texts.length)]; for (let j = r(4) + 1; j > 0; j--) { const a = r(t.length), b = a + r(12); t = r(3) ? t.slice(0, a) + bits[r(bits.length)] + t.slice(b) : t.slice(0, a) + t.slice(b) }
            const p = read(t, r(3) === 0), e = { now, typed: {}, read: {} }; for (const n in p.controls) if (r(2)) e.typed[n] = any[r(any.length)]; for (const n in p.keeps) e.typed[n] = any[r(any.length)]
            for (const w of L.wants(p, e)) { const v = {}; for (const f in (T.sources[w.source] || { gives: { device: 0 } }).gives) v[f] = any[r(any.length)]; e.read[w.key] = r(4) ? { v, at: any[r(any.length)] } : any[r(any.length)] }
            try { all(p, e); const q = read(p.text); if (!p.open && !p.cut) ok("the mended text reads the same: " + t, ...[q, p].map(x => [x.order, x.faults.map(f => f[0].replace(/^line .*/, "a line"))])); L.merge(texts[r(texts.length)], t); L.meets(good["split.piece"], t, e.typed, T) } catch (x) { wrong.push(`threw ${x} ${String(x.stack).split("\n").slice(0, 3)} at ${JSON.stringify(t)}`); return }
            if (wrong.length > 10) return
        }
    })

    // ---- 12 parts: read, check, values
    if (share === 0) safe("speed", () => {
        const t = 'root = Card("Twelve parts", [top, trend, who, load, note, more, wide, half, go])\n' + F.good["network.piece"].split("\n").filter(l => /^(n|down|up|trend|p|who) =/.test(l)).join("\n") + '\ntop = Row([down, up, use, heat])\nc = Source("cpu", {}, 2)\nuse = Stat("Processor", c.use)\nheat = Stat("Temperature", c.temperature)\nm = Source("memory")\nload = Progress("Memory", m.used, m.total)\nnote = Text("{m.free} are free, {c.mode}")\nmore = Chart(p.rows, "name", "down")\nwide = Slider("Goal", 1, 12, 8)\nhalf = Stat("Half", wide / 2)\ngo = Button("Copy", Do("copy", {value: c.mode}))\n'
        const p = read(t); ok("12 parts", [p.faults, p.order.length - 1], [[], 12]); const e = env(p), times = []
        for (let i = 0; i < 40; i++) { const a = Date.now(); for (let j = 0; j < 5; j++) { const q = read(t); L.wants(q, e); for (const n of ["root"].concat(q.order)) L.shown(q, n, e) } times.push((Date.now() - a) / 5) }
        notes.push(`12 parts, read, checked and worked out: first ${times[0].toFixed(1)} ms, median ${times.sort((a, b) => a - b)[20].toFixed(1)} ms`); yes(`12 parts took ${times[20]} ms`, times[20] < 10)
    })
    return [wrong, notes]
}
