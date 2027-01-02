import QtQuick
import Quickshell
import Quickshell.Io
import "hits.js" as H

// Everything the Line can find. A hit: name, note (what Enter does), key (what it is), act()
Item {
    id: f
    property bool open: false; property string text: ""; property var history: []; property string missing: ""; property string asked: ""; property string doing: ""; property bool news: false      // the last question to Astrid, what she does about it, and that her answer was not seen yet
    signal ask(text: string); signal card(name: string); signal back(name: string); signal answer(); signal opens(name: string); signal write(text: string); signal root(action: string, args: var); signal finished()
    readonly property int most: 7; property alias finds: more
    Finds { id: more; open: f.open; text: f.text; onOpens: name => f.opens(name); onRoot: (action, args) => f.root(action, args); onWrite: text => f.write(text); onFinished: f.finished() }
    readonly property string q: H.fold(text.trim())
    readonly property string home: Quickshell.env("HOME")

    readonly property var cards: ({
        wifi: ["Wi-Fi", "wifi", "network", "internet", "wireless", "wlan", "hotspot", "wifi password", "no internet", "turn off wifi", "airplane mode", "tailscale", "tailnet"], bluetooth: ["Bluetooth", "headset", "headphones", "earbuds", "airpods", "mouse", "turn off bluetooth"], sound: ["Sound", "volume", "speakers", "microphone", "audio", "no sound"], camera: ["Camera", "webcam", "mirror", "selfie", "how do i look"],
        screen: ["Screen", "brightness", "display", "monitor", "resolution", "zoom", "bigger letters", "larger text", "make text bigger", "font size", "text size", "too small", "turn off the screen"], power: ["Power", "battery", "charging", "energy", "performance"], model: ["Model", "key", "provider", "astrid"],
        zone: ["Time zone", "timezone", "clock", "change the time", "wrong time", "travel", "utc"],
        tries: ["Who tried to unlock", "who tried to open the lock", "failed unlocks", "lock log", "face log", "intruders", "strangers", "wrong faces", "unauthorized"],
        keys: ["Keys", "help", "keyboard", "shortcuts", "hotkeys", "how do i", "what can you do", "what can i do", "menu", "copy", "paste", "split screen", "side by side", "two windows", "full screen", "maximize", "minimize"] })
    // Refused while the system is being changed. Nobody shall hold the power button then
    function power(what) { return ["sh", "-c", 'systemctl "$0" || exec /usr/lib/astrid/line say "Not now, something still has to finish first. Try again in a moment"', what] }
    // only: found by nothing but these words. A verb alone, "delete" for example, throws nothing away
    readonly property var orders: [
        { name: "Light theme", others: ["day", "light mode", "bright", "white", "theme", "colors", "appearance", "look"], note: Tokens.light ? "In use" : "Changes at once", run: ["/usr/lib/astrid/theme", "light"] },
        { name: Tokens.glass ? "Glass off" : "Glass", others: ["glass", "glass theme", "transparent", "see-through", "blur", "theme", "appearance", "look"], note: Tokens.glass ? "Solid windows again" : "Clear windows, by day and by night", run: ["/usr/lib/astrid/theme", "glass", "toggle"] },
        { name: "Dark theme", others: ["night", "dark mode", "black", "theme", "colors", "appearance", "look"], note: Tokens.light ? "Changes at once" : "In use", run: ["/usr/lib/astrid/theme", "dark"] },
        ...Object.keys(services).map(s => ({ name: services[s], others: ["music", "songs", "player", "play music"], note: "Opens the player", run: ["/usr/lib/astrid/music", "from", s] })),
        { name: "Another wallpaper", others: ["background", "change the wallpaper", "next wallpaper", "change the background", "desktop picture"], note: Facts.wall.on ? Facts.wall.name : "Off", act: () => Facts.hang("next") },
        ...Facts.wall.on && !Facts.wall.stays ? [{ name: "Keep this wallpaper", others: ["wallpaper stays"], only: /wall|keep|backg/, note: Facts.wall.name, act: () => Facts.hang("keep") }] : [],
        { name: Facts.wall.on ? "Turn the wallpaper off" : "Turn the wallpaper on", others: ["wallpaper off", "wallpaper on", "no wallpaper", "plain background"], only: /wall|backg/, note: Facts.wall.on ? "Leaves the plain ground" : "", act: () => Facts.hang(Facts.wall.on ? "off" : "on") },
        ...Facts.wall.all.map(n => ({ name: n + " wallpaper", others: ["wallpaper " + n], only: /\w wallp|wallp\w* \w/, note: n === Facts.wall.name ? "Hangs there" : "", act: () => Facts.hang(n) })),
        { name: Awake.on ? "Let it sleep again" : "Stay awake", others: ["caffeinate", "caffeine", "coffee", "keep awake", "do not sleep", "no sleep"], only: /^(?!sl)/, note: Awake.on ? "It stays awake now" : "No lock and no sleep until you end it", act: () => Awake.keep(Awake.on ? 0 : -1) },
        { name: "Quick actions", others: ["control center", "quick settings", "toggles", "islands", "top bar"], note: "Super+A", run: ["/usr/lib/astrid/line", "island", "right"] },
        ...Facts.eye === "" ? [] : [{ name: Facts.eye === "off" ? "Turn the camera on" : "Turn the camera off", others: ["webcam off", "webcam on", "block the camera", "camera off", "camera on"], only: /cam/, note: Facts.eye === "off" ? "Enter, then Super+Y" : "For every program, until you turn it on", act: () => Facts.look(Facts.eye === "off") }],
        ...!Facts.hasFace ? [] : [{ name: Facts.knowsFace ? "Learn my face again" : "Let my face open the lock", others: ["face unlock", "face id", "windows hello", "unlock with my face", "infrared"], only: /face|hello|infra/, note: Facts.knowsFace ? "Adds to it, such as your glasses" : "Enter, then Super+Y", act: () => Facts.face(true) }],
        ...!Facts.knowsFace ? [] : [{ name: "Forget my face", others: ["face unlock off", "turn off face unlock", "delete my face"], only: /face/, note: "Only the password opens the lock then", act: () => Facts.face(false) }],
        ...!Facts.mic?.audio ? [] : [{ name: Facts.muted ? "Turn the microphone on" : "Turn the microphone off", others: ["mute me", "unmute me", "mute the microphone", "unmute the microphone", "mic off", "mic on"], only: /mic|mute/, note: Facts.muted ? "Programs hear you again" : "Nobody hears you", act: () => Facts.mic.audio.muted = !Facts.muted }],
        { name: "Tour", others: ["first steps", "introduction", "tutorial", "welcome", "getting started", "show me around"], note: "Shows the first steps again", run: ["/usr/lib/astrid/line", "tour"] },
        { name: "Secure Boot", others: ["only signed systems start", "uefi", "firmware"], only: /secur|boot|uefi|firm/, note: "Only what is signed starts here. Enter, then Super+Y", act: () => f.root("secure-boot", {}) },
        { name: "Lock", others: ["lock the screen"], note: "Locks the screen", run: ["/usr/lib/astrid/lock-now"] },
        { name: "Screenshot", others: ["picture of the screen", "print screen", "capture"], only: /^(?!prin?t?$)/, note: "The Print key does it too", run: ["sh", "-c", "sleep .3; exec niri msg action screenshot"] },      // when the Line is gone
        { name: "Sleep", others: ["suspend", "sleep mode"], note: "Sleeps until you press a key", run: power("suspend") },
        { name: "Restart", others: ["reboot"], note: "Closes everything and starts again", sure: true, run: power("reboot") },
        { name: "Shut down", others: ["shutdown", "power off", "turn off", "switch off", "poweroff", "off", "turn of"], note: "Closes everything and turns off", sure: true, run: power("poweroff") },
        { name: "Sign out", others: ["log out", "logout", "log off", "log me out"], note: "Closes everything of yours", sure: true },
        { name: "Forget this chat", others: ["delete this chat", "forget what i said"], only: /ch|forg/, note: "Also what Astrid read in it", sure: true, act: () => Core.forget() },
        ...begin === "fresh" ? [] : [begin === "once" ? { name: "Bring everything back", others: ["remember what was open", "start fresh once"], only: /fresh|bring|remember w/, note: "The next time you sign in", run: ["/usr/lib/astrid/flares", "once"] }
            : { name: "Start fresh once", others: ["empty desktop", "forget what was open"], only: /fresh|empty d|forget w/, note: "Nothing comes back the next time you sign in", sure: true, run: ["/usr/lib/astrid/flares", "once"] }],
        begin === "fresh" ? { name: "Bring everything back", others: ["remember what was open", "start fresh always"], only: /fresh|bring|remember w/, note: "Every time you sign in", run: ["/usr/lib/astrid/flares", "fresh"] }
            : { name: "Start fresh always", others: [], only: /fresh/, note: "Forgets what is open, every time you sign out", sure: true, run: ["/usr/lib/astrid/flares", "fresh"] },
        { name: "Install a program", others: ["app store", "software", "new program", "download a program"], note: "Type its name", stay: true, act: () => f.write("install ") },
        { name: "Printers", others: ["print", "printing"], note: "Sets printing up, then opens its page", run: ["sh", "-c", "{ [ -x /usr/bin/cupsd ] || os-sys install cups; } && { systemctl -q is-active cups.socket || os-sys service enable cups; } && { lpstat -r >/dev/null; exec firefox http://localhost:631/admin; }"] },
        { name: "Remove a program", others: ["uninstall"], note: "Type its name", stay: true, act: () => f.write("remove ") },
        { name: "Ctrl+Z takes back the last thing", others: ["undo"], note: "In a text, mail, files and notes", stay: true, act: () => {} }]
    FileView { id: begins; path: f.open ? (Quickshell.env("XDG_CONFIG_HOME") || f.home + "/.config") + "/astrid/start" : ""; blockLoading: true; printErrors: false }        // how the next start begins, read anew each time the Line opens
    readonly property string begin: begins.text().trim()

    // Worked out once for each program, not for each key. Without those that nobody means: parts of others, and tools for hardware that would be the answer to "help" and "video"
    // Nautilus goes by that name, as Files is ours. Ctrl+Delete asks how to remove one
    readonly property var apps: DesktopEntries.applications.values.filter(e => !/^(foot-server|footclient|lstopo|cmake-gui|qv4l2|qvidcap)$/.test(e.id) && !lost.includes(e.id)).map(e => { const name = e.id === "org.gnome.Nautilus" ? "Nautilus" : e.id === "foot" ? "Terminal" : e.name; return { key: "app:" + e.id, name, note: "Opens", names: [H.fold(name)], others: [e.id === "foot" ? "foot" : "", e.genericName, ...e.keywords].filter(Boolean).map(H.fold), act: () => start(e), toss: () => f.write("remove " + e.id) } })
    // Those whose entry says itself that the program is not there: ours for Firefox stays when Firefox goes. Quickshell does not look at that
    property var lost: []
    Process { id: tries; running: true; stdout: StdioCollector { onStreamFinished: f.lost = text.split("\n").filter(Boolean) }
        command: ["sh", "-c", 'IFS=:; for d in $1; do grep -Hsm1 ^TryExec= "$d"/applications/*.desktop; done | while IFS= read -r l; do command -v "${l#*.desktop:TryExec=}" >/dev/null || { l=${l%%.desktop:*}; echo "${l##*/}"; }; done', "sh", (Quickshell.env("XDG_DATA_HOME") || home + "/.local/share") + ":" + (Quickshell.env("XDG_DATA_DIRS") || "/usr/local/share:/usr/share")] }
    Connections { target: DesktopEntries.applications; function onValuesChanged() { tries.running = true } }
    readonly property var settings: Object.keys(cards).filter(k => k !== "tries" || Facts.hasFace).map(k => ({ key: "card:" + k, name: cards[k][0], note: k === "keys" ? "Shows them" : k === "tries" ? Facts.tries?.new ? Facts.tries.new + " new" : "Faces the lock did not know" : "Settings", names: [H.fold(cards[k][0])], others: cards[k].slice(1).concat(k === "keys" || k === "tries" ? [] : ["settings", "preferences"]), stay: true, act: () => f.card(k) }))
    readonly property var system: orders.map(o => ({ key: "do:" + o.name, name: o.name, note: o.note, sure: o.sure, only: o.only, stay: o.stay, names: [H.fold(o.name)], others: o.others, act: () => o.act ? o.act() : o.run ? Quickshell.execDetached(o.run) : Niri.act("Quit", { skip_confirmation: true }) }))
    readonly property var earlier: history.slice().sort((a, b) => b.when - a.when).map(s => { const when = Qt.formatDateTime(new Date(s.when * 1000), "MMM d, h:mm AP"), own = !/^\d/.test(s.name), name = "Go back to " + (own ? s.name : when), why = H.flat(s.why); return { key: "state:" + s.name, name: name, note: own ? when : why[0]?.toUpperCase() + why.slice(1), names: ["go back", H.fold(name)], others: ["undo", "earlier state", "restore", "undo the update", "before the update"], stay: true, act: () => f.back(s.name) } })
    property var files: []

    function start(e) { f.opens(H.flat(e.name)); const c = e.runInTerminal ? ["foot", ...e.command] : [...e.command]; Niri.spawn(e.workingDirectory ? ["env", "-C", e.workingDirectory, ...c] : c) }
    function file(path) {
        const folder = path.endsWith("/"), p = folder ? path.slice(0, -1) : path, cut = p.lastIndexOf("/"), name = p.slice(cut + 1)
        return { key: "file:" + path, name: name, note: (folder ? "Folder in " : "In ") + (p.slice(0, cut) + "/").replace(home + "/", "~/").replace(/(.)\/$/, "$1"), names: [H.fold(name)], act: () => { if (folder) return more.sheet(p, H.flat(name)); f.opens(H.flat(name)); Niri.spawn(["gio", "open", p]) } }
    }
    // By the same name and number as under Super
    function pane(w) { const piece = Keeper.is(w), app = Niri.nameOf(w), title = Niri.titleOf(w), name = title && title !== app ? app + ": " + title : app, n = Niri.numberOf(w.id); return { key: piece ? "piece:" + app : "window:" + w.id, name: name, note: "Goes there" + (n ? ", Super+" + n : w.workspace_id !== Niri.here?.id && Niri.workspaces.find(x => x.id === w.workspace_id)?.name ? ", in " + Niri.flareOf(w.workspace_id) : ""), names: [title, app, name].map(H.fold), others: piece ? Keeper.rows.find(h => h.name === app)?.others ?? ["pieces"] : w.app_id === "astrid-sheet" ? more.also(app) : [], toss: piece ? () => Keeper.toss(app) : null, act: () => Niri.go(w.id), shut: () => Niri.spawn(["/usr/lib/astrid/shut", String(w.id)]) } }
    // "close" is the window one comes from, "close blender" that one
    function closes(w) { const h = pane(w), here = w.id === Niri.last; return { key: "close:" + w.id, name: "Close " + h.name, note: here ? "Super+W" : "", names: ["close ", "quit ", "exit "].map(v => v + H.fold(Niri.nameOf(w))), others: here ? ["close this window", "close the window", "close window"] : [], act: h.shut } }
    // What one can do with Flares and with the window one comes from. Only Astrid's own engine has them
    readonly property var flares: (Niri.field?.flares ?? []).filter(x => !x.deleted).map(x => Niri.workspaces.find(w => w.id === x.workspace)).filter(w => H.flat(w?.name)).map(w => ({ key: "flare:" + w.id, name: w.name, note: w.is_focused ? "You are in this Flare" : "Goes to this Flare", names: [H.fold(H.flat(w.name))], others: ["flares", ...more.also(H.flat(w.name))], act: () => Niri.visit(w.id) }))
    readonly property var deeds: {
        const gone = Niri.field?.flares.find(x => x.deleted), w = Niri.windows.find(w => w.id === Niri.last), at = Niri.at?.things.find(t => t.id === w?.id), app = at && Niri.nameOf(w), l = []
        if (gone) l.push({ key: "do:undelete", name: "Bring back " + (Niri.flareOf(gone.workspace) || "the Flare"), note: "It was just deleted", others: ["undo", "undelete", "deleted flare"], act: () => Niri.act("Field", { what: "undelete-flare" }) })
        if (at) l.push({ key: "do:read", name: "Read " + app + " at rest", note: at.read ? "It is on. Enter ends it" : "Larger text beside your work", others: ["larger text", "readable", "bigger text"], act: () => Niri.act("Field", { what: "read", id: w.id }) })
        if (Niri.at) l.push({ key: "do:name", name: "Name this Flare", note: "Type its name", others: ["rename flare"], stay: true, act: () => f.write("Name this Flare ") },
            { key: "do:new", name: "New Flare", note: "An empty place", others: ["new workspace"], act: () => Niri.act("Field", { what: "new-flare" }) })
        if (Niri.at?.things.length) l.push({ key: "do:delete", name: "Delete this Flare", note: "Super+Shift+N brings it back", others: ["remove flare", "close flare"], only: /fl/, act: () => Niri.act("Field", { what: "delete-flare" }) })
        if (Niri.field?.distance === 0) l.push({ key: "do:afar", name: "All Flares from afar", note: "Super+Z", others: ["overview", "workspaces", "zoom out"], act: () => Niri.act("Field", { what: "further" }) })
        return l.map(h => Object.assign(h, { names: [H.fold(H.flat(h.name))] }))
    }
    // "Name this Flare harbor"
    function naming(name) {
        const other = Niri.taken(name, Niri.here.id), free = !other
        return { key: "name", name: free ? `Name this Flare "${name}"` : `Another Flare is called "${other}"`, note: free ? "Gives it this name" : "Type another name", stay: !free, act: () => { if (free) { Niri.rename(Niri.here.id, name); Keeper.said(`This Flare is called "${name}" now`, false) } } }
    }
    function tune(words) { return { key: "music", name: `Play "${words}"`, note: services[from], act: () => { f.opens(services[from]); Niri.spawn(["/usr/lib/astrid/music", "play", words]) } } }
    // Where music comes from: the one that was opened last. bin/music writes it
    readonly property var services: ({ youtube: "YouTube Music", apple: "Apple Music" }); property string from: "youtube"
    FileView { path: (Quickshell.env("XDG_CONFIG_HOME") || f.home + "/.config") + "/astrid/music.json"; watchChanges: true; printErrors: false; onFileChanged: reload(); onLoaded: { try { const v = JSON.parse(text()).from; if (v in f.services) f.from = v } catch (e) {} } }
    // "note buy a cable" goes into the note of today, and nothing opens. Until the clerk has it the words are kept as a row
    function noting(words) { return { key: "write", name: `Note "${words}"`, note: "Into the note of today", act: () => writes(words) } }
    function writes(words) { Keeper.sheet({ do: "word", at: "notes:", word: "add", text: words }, r => { if (!r.error) return Keeper.said("Noted", false); Keeper.note("write " + words, `Note "${words}"`, "Not written yet. Enter tries again", () => writes(words)); Keeper.said("Not noted: " + H.flat(r.error) + ". The words are in the Line", true) }) }
    function note(x) { return { key: "note:" + x.id, name: Notes.said(x), note: Notes.does(x), act: () => Notes.act(x), shut: () => x.dismiss() } }

    // Used lately: keys, the newest first
    property var used: []
    function use(key) { if (!/^(app|card|file|piece|at):/.test(key) || /^at:(tab|find|mail:.|world:(?!devices$).|arch|flathub|remove|update|\/.*:\d+$)/.test(key)) return; used = [key, ...used.filter(k => k !== key)].slice(0, 40); store.setText(JSON.stringify(used)) }
    FileView { id: store; path: Quickshell.statePath("used.json"); blockLoading: true; printErrors: false; onLoaded: try { f.used = JSON.parse(text()).filter(k => typeof k === "string") } catch (e) {} }
    function again(key) { return key.startsWith("file:") ? file(key.slice(5)) : [...apps, ...settings, ...pieces, ...more.names].find(h => h.key === key) }
    readonly property var pieces: Keeper.rows.filter(h => !h.gone && !Keeper.pane(h.name))      // the others stand there as windows
    // Their names as text in between: a new empty list with each key would have all rows made twice
    readonly property string fits: open && q ? Keeper.fitting(q).join(" ") : ""; readonly property var ready: Keeper.ready.filter(r => fits.split(" ").includes(r.source))
    onFitsChanged: Keeper.wanted = fits.split(" ").filter(Boolean)

    // ---- who is in this computer. Facts counts them, whichever way they came. A door that root has shut is the first row until it is open again
    readonly property var guests: Facts.guests ?? []
    readonly property bool barred: !!Facts.nobody; readonly property var again_: ({ key: "do:let-again", name: "Nobody gets in. Let in again", note: "Enter, then Super+Y", names: ["let in again", "nobody gets in"], others: ["let my devices in again", "let everybody in again", "let my mac in", "let my phone in", "everybody is out", "remote", "ssh", "shell", "sign in", "connect", "tailscale", "firewall", "unlock", "allow"], stay: true, act: () => f.root("let-again", {}) })
    function world(id) { Niri.spawn(["/usr/lib/astrid/line", "world", id]) }
    function clock(t) { const d = new Date(t * 1000); return Qt.formatDateTime(d, d.toDateString() === new Date().toDateString() ? "h:mm AP" : "MMM d, h:mm AP") }
    readonly property var lookups: ["signed in", "ssh", "shell", "guests", "visitors", "remote"]      // what somebody types to find who is in here, also by what a program calls it
    // One visit takes an end by itself if it has an "id" (Facts.out). All of them end with Escape
    function visit(g) {
        const who = g.name ? News.called(g.name, 40) : "", thing = g.thing ? News.called(g.thing, 40) : "this computer", how = g.does ?? (g.kind === "page" ? "looks" : g.kind)
        const says = { looks: " looks at " + thing, works: (g.thing === "the whole screen" ? " works on " : " works in ") + thing, asks: " asks Astrid", lists: " looks at the list of devices", puts: " puts " + thing + " out for good", empties: " puts everybody out", shell: " is signed in here", program: " uses a program here" + (g.thing ? ": " + thing : ""), chat: " reads a chat with Astrid" }[how] ?? " is here"
        return { key: "guest:" + how + who + thing + (g.id ?? ""), who: H.fold(who || "somebody"), name: (who || "Somebody") + says + (who ? "" : ", from an unknown machine"), names: [], others: lookups, note: "Since " + clock(g.since) + (g.id ? ", Ctrl+Delete puts it out" : ", hold Esc to put all out"), toss: g.id ? () => Facts.out(g) : null, act: () => world("device/laptop") }
    }
    function visits() {
        const l = guests.map(visit); const was = { key: "guest:", name: "Who was here", names: ["who was here", "who is here"], others: lookups, note: l.length > most - 2 ? l.length - most + 2 + " more now, and the last 30 days" : "The last 30 days", act: () => more.sheet("world:who", "Who was here") }
        if (!l.length && Facts.inside) was.name = Facts.inside, was.note = "Enter shows who was here"      // Facts knows whether every way in is counted, and says no more than that
        return [...l.slice(0, most - 2), was]
    }
    // ---- the way in from outside for the person's own devices. Facts reads who may and who asks. Root asks for the yes; what only takes away needs none
    readonly property var asks_: Facts.asker ? [{ key: "door:asks", name: Facts.asker.name + " asks to be let in, " + Facts.asker.digits, note: "Enter, if it shows these figures", stay: true, act: () => f.write("Let " + Facts.asker.name + " in") }] : []
    readonly property var ways: {
        const a = Facts.asker, l = [], others = ["phone", "tablet", "iphone", "ipad", "from my phone", "on my phone", "with my phone", "remote", "remote access", "remote desktop", "remote control", "outside", "from outside", "another device", "show my screen", "share my screen", "screen sharing", "qr code", "allow", "let"], one = "let a device in"      // a single word finds only the row that is called so here, see add()
        const row = (key, name, note, names, act, more) => l.push(Object.assign({ key: "door:" + key, name, note, names: names.concat(H.fold(name)), others, stay: true, act }, more)), root = (action, args) => () => f.root(action, args)
        if (barred) return l      // "Let in again" comes first then
        const lets = (key, may, note, ask, work) => row(key, `Let ${a.name} in: it may ${may}`, note, [], root("let-in", { id: a.id, ask, work }))
        if (a) { lets("look", "look", "Enter, then Super+Y", false, false); lets("ask", "look and ask Astrid", "She can read it your mail and files", true, false) }
        if (a && hands) { lets("work", "look and work", "It can do everything you can do", false, true); lets("both", "look, work and ask Astrid", "It can do everything you can do", true, true) }
        if (Facts.door) row("let", "Let a device in", "Shows the address, and a code for its camera", [one], () => more.sheet("world:page", "The address"), { stay: false })
        else { if (missing) row("https", "Turn on https at Tailscale", "Opens its page. Then come back to this", [one], () => { Niri.spawn(["firefox", missing]); f.opens("Tailscale") }, { stay: false }); row("name", "Give the laptop another name first", "Its name will stand in a public list", [], () => f.write("Name this laptop "), { names: [one] }); row("let", "Let a device in", "Opens a page for it. Enter, then Super+Y", [one], root("door", { open: true })) }
        for (const g of Facts.allowed) row("out" + g.id, g.name + " can get in" + (g.ask && g.work ? ", work and ask Astrid" : g.work ? " and work" : g.ask ? " and ask Astrid" : "") + " since " + day_(g.since), "Put it out for good", [`put ${H.fold(g.name)} out for good`, "put it out for good"], root("let-go", { id: g.id }), { others: ["who can get in", "who may look", "lost", "lost phone", "lost device", "my phone is lost", "i lost my phone", "forget a device", H.fold(g.name), ...others], sure: true, stay: false })
        if (Facts.door) row("shut", "Close the page for your devices", "Then each has to be let in again", ["close the door"], root("door", { open: false }), { others: ["who can get in", "who is looking", "stop", "stop sharing", "stop my phone", "stop my phone from looking", "disconnect", "disconnect my phone", "remote", "outside", "from outside", "close", "door", "page"], sure: true, stay: false })
        return l
    }
    readonly property bool hands: !!Niri.field && "guest" in Niri.field      // the engine that runs can take keys from outside. After an update the old one still does not, until the next sign-in
    // What each of them may do from now on. More needs a yes here and the password, less needs neither. Those that only look and may work now come first
    function rights(l, less) {
        const row = (g, key, name, note, may) => ({ key: "door:" + key + g.id, name: g.name + name, note, names: [H.fold(g.name + name)], others: [], stay: key !== "only", act: () => f.root("may", Object.assign({ id: g.id, ask: g.ask, work: g.work }, may)) })
        return [...less || !hands ? [] : l.filter(g => !g.work).map(g => row(g, "work", " may also work", "Enter, then Super+Y", { work: true })), ...less ? [] : l.filter(g => !g.ask).map(g => row(g, "ask", " may also ask Astrid", "She can read it your mail and files", { ask: true })),
            ...l.filter(g => g.ask || g.work).map(g => row(g, "only", " may only look from now on", "At once", { ask: false, work: false }))]
    }
    function called_(who) { const l = who ? Facts.allowed.filter(g => H.fold(g.name) === who) : []; return l.length ? l : Facts.allowed }
    // "Let my phone type": the rows for that. If it may already, or there is nothing to take away, first that it is so, in a row that does nothing: whoever presses Enter once more must not put it out
    function may(o) {
        const l = called_(o.who), r = rights(l, o.less); if (!l.length || Facts.asker && !o.less) return ways
        return (o.less ? r.length : l.some(g => !g.work)) ? r : [...l.map(g => ({ key: "door:so" + g.id, name: g.name + (o.less ? " may only look now" : " may work here already"), note: "", stay: true, act: () => {} })), ...r]
    }
    // "Leave it open for my phone until 6". With several devices and none named, first which one. The window is the one that was meant or used last, but none that nobody outside could see
    function leaving(o) {
        const l = called_(o.who), till = Qt.formatTime(new Date(o.until.at), "h:mm AP"), note = o.until.most ? "12 hours at most: until " + till : "Until " + till + ", or sooner when you come back"
        if (!l.length) return ways
        if (l.length > 1) return l.map(g => { const name = `Leave ${o.all ? "everything" : o.app || "it"} open for ${g.name}${o.when && " " + o.when}`; return { key: "leave:" + g.id, name, note, stay: true, act: () => f.write(name) } })
        const g = l[0], when = w => (w.focus_timestamp?.secs ?? 0) + (w.focus_timestamp?.nanos ?? 0) / 1e9, seen = Niri.windows.filter(w => w.app_id !== "astrid-home" && !H.hidden(w)).sort((a, b) => (b.id === Niri.last) - (a.id === Niri.last) || when(b) - when(a))
        const w = o.app ? seen.find(w => H.fit(o.app, H.fold(Niri.nameOf(w))) > 49) : seen[0], thing = w && H.brief(Niri.nameOf(w).replace(/[“”]/g, "'"), 24)
        const rows = (window, thing, name) => [false, true].filter(work => !work || g.work).map(work => ({ key: "leave:" + window + work, name: `Leave ${name} open for ${g.name}: it may ${work ? "also work" : "look"}`, note, stay: true, act: () => f.root("leave-open", { id: g.id, window, thing, work, until: Math.floor(o.until.at / 1000) }) }))
        const one = w ? rows(w.id, thing, thing) : [], all = rows("all", "the whole screen", "everything"); return o.all ? [...all, ...one] : [...one, ...all]
    }
    function day_(t) { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? Qt.formatTime(d, "h:mm AP") : Qt.formatDate(d, n - d < 6 * 864e5 ? "dddd" : "MMMM d") }
    // "where was I on Tuesday", "… yesterday", "… on December 26", "… on 12/26". The last one there was
    function day(t) {
        const w = H.fold(t).match(/^where (?:was|were) (?:i|we) (?:on )?(?:last )?([a-z]+|\d{4}-\d\d-\d\d|\d{1,2}\/\d{1,2}|([a-z]{3})[a-z]*\.? (\d{1,2})(?:st|nd|rd|th)?)\s*\?*$/); if (!w) return null
        const n = new Date(), d = new Date(n.getFullYear(), n.getMonth(), n.getDate(), 12), week = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"].indexOf(w[1].slice(0, 3)), on = w[1].split("/")
        const month = w[2] ? ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].indexOf(w[2]) : on[1] ? on[0] - 1 : -1
        if (/^\d{4}/.test(w[1])) { const x = new Date(w[1] + "T12:00"); return isNaN(x) ? null : x }
        if (month >= 0) { const x = new Date(d.getFullYear(), month, w[3] ?? on[1], 12); if (x > n) x.setFullYear(x.getFullYear() - 1); return x.getMonth() === month ? x : null }
        if (w[1] === "yesterday") d.setDate(d.getDate() - 1); else if (week >= 0 && /day$/.test(w[1])) d.setDate(d.getDate() - ((d.getDay() - week + 7) % 7 || 7)); else if (w[1] !== "today") return null
        return d
    }

    // While hardly anything was used yet: what most people look for first
    readonly property var starters: ["app:firefox", "at:" + home, "app:foot", "at:notes:", "card:keys", "at:mail:"].map(again).filter(Boolean)

    // One line each, whatever a program, a page or a download calls itself. mark: what the person has chosen, known here without this list hanging on it
    readonly property var mark: ({ kept: "" })
    readonly property var own: !more.fresh ? [] : q ? found() : resting()
    readonly property bool lead: more.lead && !/^(toss|do|word):/.test(own[0]?.key)      // "remove this flare" is about something the Line has itself, "remove account" about the sheet in front
    readonly property var list: (own.length && (lead || q && more.finds.length) ? more.join(own, most, mark.kept, lead) : own).map(h => Object.assign(h, { name: H.flat(h.name) || "Without a name", note: H.flat(h.note) }))
    // Nothing typed: what came just now, what plays, the words of a sheet or the tabs of Firefox if that is where one comes from, then windows, the one you came from last, then what you used lately, then messages
    function resting() {
        const when = w => (w.focus_timestamp?.secs ?? 0) + (w.focus_timestamp?.nanos ?? 0) / 1e9, near = w => w.workspace_id === Niri.here?.id
        const panes = [...Niri.windows].sort((a, b) => near(b) - near(a) || (a.id === Niri.last) - (b.id === Niri.last) || when(b) - when(a)).map(pane)
        const said = asked ? [{ key: "answer", name: asked, note: doing || "Shows the answer", stay: true, act: () => f.answer() }] : [], first = doing || news
        const words = more.words, tabs = more.browser ? more.tabs.slice(0, most - 2) : [], here = [...more.plays, ...words, ...tabs]
        const l = [...here, ...first ? said : [], ...panes.slice(0, most - 1), ...more.tray, ...first ? [] : said, ...used.map(again).filter(Boolean)]
        const other = used.length < 4 ? [...starters, ...settings].filter(s => !l.some(h => h.key === s.key)) : []
        return [...barred ? [again_] : [], ...asks_, ...deeds.filter(h => h.key === "do:undelete"), ...more.news, ...[...l, ...other].slice(0, Math.max(most, here.length + 1)), ...Keeper.notes.filter(x => x.until > Date.now()), ...Notes.list.map(note).reverse()]
    }
    function found() {
        const t = text.trim(), all = [], url = H.address(t), v = H.sum(t), level = H.level(q), timer = H.timer(H.halves(t)), bare = H.bare(q), word_ = more.ends(t)
        if (/^(all )?(apps|programs|applications)$/.test(q)) return [...apps].sort((a, b) => a.names[0].localeCompare(b.names[0]))
        if (/^pieces?$/.test(q)) return [...Keeper.rows.filter(h => !h.gone).map(h => { const w = Keeper.pane(h.name); return w ? Object.assign(pane(w), h.note === "Opens" ? {} : { note: h.note }) : h }), { key: "ask", name: t, note: "Asks Astrid", stay: true, act: () => f.ask(t) }]
        // What is open wins over opening it again, however often that was done, but not over a better match
        // A piece also stands by when a sentence names it, but Enter still asks Astrid
        const said = h => { const n = h.names[0] || h.names[1]; return /^piece:/.test(h.key) && n.length > 3 && (" " + q + " ").includes(" " + n + " ") ? 40 : 0 }
        // The way in from outside is called by whole sentences, and one word of them, "show", "get" or "code", means something else
        // What does something at once wants more than its letters in order: "thea" is not "To the trash", and "the" alone is not either
        const add = (hits, plus) => { for (const h of hits) { if (h.only && !h.only.test(q)) continue; if (/^door:/.test(h.key) && !q.includes(" ") && !h.others.some(o => !o.includes(" ") && o.startsWith(q))) continue; const word = /^word:/.test(h.key); if (word && /^(the|to|by|with|as|it|and|this|for|of|in(to?)?)$/.test(q)) continue; const s = Math.max(H.score(q, h.names, h.others, word), bare === q ? 0 : H.score(bare, h.names, h.others, word), said(h)), i = used.indexOf(h.key); if (s > (word || /^do:/.test(h.key) ? 30 : 0)) all.push([s + plus + (i < 0 ? 0 : Math.max(0, 5 - i / 4)), h]) } }
        if (v !== null) all.push([300, { key: "sum", name: "= " + v, note: "Copies it", act: () => { Quickshell.clipboardText = String(v); Keeper.said(H.asked(t) + " = " + v + ". Copied", false) } }])      // who asked aloud never saw the row, and may have been misheard
        if (level) all.push([300, { key: "level", name: level.name, note: level.note, act: () => Niri.spawn(level.run) }])
        if (/^((what('s| is)? )?(the |today's )?(time|date|day)( is it)?( today)?|today)\??$/.test(q.replace("’", "'"))) { const now = Facts.time + ", " + Qt.formatDate(new Date(), "dddd, MMMM d"); all.push([300, { key: "now", name: now, note: "Copies it", act: () => { Quickshell.clipboardText = now; Keeper.said("Copied: " + now, false) } }]) }
        const on = day(t); if (on) all.push([300, { key: "day", name: Qt.formatDate(on, "dddd, MMMM d"), note: "Shows it in the world", act: () => world("day/" + Qt.formatDate(on, "yyyy-MM-dd")) }])
        if (/^who( is|'s|s)? (in )?(here|there|in|in my computer|in this computer|on my computer|on this computer|signed in( here)?)( now)?\s*\?*$/.test(q.replace("’", "'"))) visits().forEach(h => all.push([300, h])); else add(visits(), -3)        // below what is called so: "shell" is a terminal first
        const put = q.match(/^put (.+) out$/)?.[1]; if (put) guests.map(visit).filter(h => h.toss && h.who.includes(put)).forEach(h => all.push([300, { key: "out" + h.key, name: "Put it out: " + h.name, note: "At once", act: h.toss }]))
        const where = q.replace("’", "'").match(/^where(?: is|'s|s)? (?:my |the )?(.+?)\s*\?*$/)?.[1]; for (const h of more.things) if (where && h.names[0].startsWith(where)) all.push([300, h]); else add([h], 3)
        if (barred) add([again_], 4)
        const mine = Facts.allowed.map(g => H.fold(g.name)), open_ = hands && !barred ? H.leaves(q, mine, Date.now()) : null, may_ = hands && !barred ? H.works(q, mine) : null
        if (open_) leaving(open_).forEach(h => all.push([300, h])); else if (may_) may(may_).forEach(h => all.push([300, h]))
        else if (H.outside(q)) ways.forEach(h => all.push([300, h]))
        else if (/^who (can|may) (get in|come in|look|work)( here)?\s*\?*$/.test(q)) { ways.filter(h => /^door:(out|shut|let$)/.test(h.key)).forEach(h => all.push([/^door:let/.test(h.key) ? 299 : 300, h])); rights(barred ? [] : Facts.allowed).forEach(h => all.push([298, h])) }
        else { ways.forEach(h => add([h], /^door:(look|ask|work|both)$/.test(h.key) ? 5 : 2)); if (!barred) add(rights(Facts.allowed), 2) }
        const host = Facts.door ? null : H.hostname(t); if (host) all.push([300, { key: "host", name: `Name this laptop "${host}"`, note: "Enter, then Super+Y", stay: true, act: () => f.root("hostname", { name: host }) }]); else if (host === "") all.push(...ways.filter(h => h.key === "door:name").map(h => [300, h]))
        const name = Niri.at && H.naming(t); if (name) all.push([300, naming(name)])
        if (url) all.push([/\/|^www\./.test(t) ? 200 : 60, { key: "web", name: t, note: "Opens in Firefox", act: () => { f.opens(t); Niri.spawn(["firefox", url]) } }])
        if (timer) all.push([300, { key: "timer", name: timer.name + ", " + H.span(timer.minutes), note: "Starts a timer", act: () => Keeper.time(timer, t) }])
        // Many a Flare is called after the first program in it. Who types that name means the program
        for (const h of flares) add([h], apps.some(a => h.names[0].startsWith(a.names[0])) ? -1 : 8)
        // For a word or two it comes before a setting, but not before a piece that is called so; in a sentence it only stands by, and Enter asks Astrid
        const made = Keeper.kept.some(x => H.score(q, [H.fold(x.name)]) > 60)
        for (const r of ready) all.push([q.split(/\s+/).length > 2 ? 55 : made ? 65 : 85, { key: "look:" + r.source, name: r.said, note: "Puts it beside your work", act: () => r.make(t) }])
        add(Keeper.notes.filter(x => x.until > Date.now()), 0); add(pieces.filter(h => !ready.some(r => r.piece.title === h.name)), 6); add(Keeper.rows.filter(h => h.gone), -20); if (/^(throw|delete|remove) /.test(q)) add(Keeper.tosses, 5)
        add(more.words, 12); add(more.tray, 9); add(more.names, 3)
        for (const l of [more.news.filter(n => !more.names.some(h => h.key === n.of)), more.plays, more.tabs]) add(l, -1)      // a sender, a song and a page call themselves what they like: "sleep" goes on meaning what it does
        if (word_) all.push([300, word_]); const said_ = t.match(/^(note|write down|music|play)[,:]? +(.+)$/i); if (said_) all.push(/^[nw]/i.test(said_[1]) ? [300, noting(said_[2])] : [/^p/i.test(said_[1]) ? 99.5 : 88, tune(said_[2])])
        add(Niri.windows.map(pane), 11); if (/^(close|quit|exit)\b/.test(q)) add(Niri.windows.filter(w => q.includes(" ") || w.id === Niri.last).map(closes), 5); add(deeds, 0); add(apps, 0); add(settings, 2); add(system, 0); add(earlier, -5); add(files.filter(h => !more.names.some(n => h.key === "file:" + n.at + "/")), -15)
        all.forEach((a, i) => a.push(i)); all.sort((a, b) => b[0] - a[0] || a[2] - b[2])      // Qt's sort mixes up what is equal
        const best = all.length ? all[0][0] : 0, first = !!Keeper.carried?.name || best < 300 && (t.includes("?") || !Core.none && (bare.split(/\s+/).length > 2 && best < 60 || !best))      // what the clerk finds later does not take the place of "Asks Astrid", unless she could not answer anyway
        const l = all.slice(0, /^(settings|preferences)$/.test(q) ? settings.length : most - 1).map(a => a[1]); if (l[0]?.key === "door:name" && l[1]?.key === "door:let") l[1] = Object.assign({}, l[1], { first: true })      // the name is only offered: Enter means what was asked for
        return [...l, { key: "ask", name: t, note: /^The exact place/.test(Keeper.carried?.data) ? "The exact place goes to Astrid" : "Asks Astrid", stay: true, first: first, act: () => f.ask(t) }]
    }

    // Files by name: looked for on the side, from three letters on. What was found before stays and is sorted again with each key
    readonly property string words: open ? q.split(/\s+/).sort((a, b) => b.length - a.length).join(" ") : ""; readonly property string word: words.split(" ")[0]      // the longest first
    property bool looked: false      // the kept states are read once each time the Line opens: there may be new ones
    onOpenChanged: if (!open) looked = false
    onWordsChanged: { if (words.split(" ")[0].length > 2) wait.restart(); else { wait.stop(); look.running = false; files = [] } if (!looked && /^(go|back|undo|before|state|earl|rest)/.test(q)) { looked = true; f.wantStates() } }
    signal wantStates()
    // First what has all the words in its name: of the longest alone there can be more than 300
    Timer { id: wait; interval: 60; onTriggered: look.exec(["timeout", "3", "sh", "-c", 'c=$(command -v fd || command -v fdfind) && { f() { "$c" -0iF --color=never --max-results 300 -E node_modules "$@" "$HOME"; }; a=$1; shift 2; n=$#; for w; do set -- "$@" "--and=$w"; done; shift $n; [ $n = 0 ] || f "$@" -- "$a"; f -- "$a"; exit; }
exec find "$HOME" -xdev -name ".*" -prune -o -iname "*$2*" \\( -type d -printf "%p/\\0" -o -print0 \\)', "sh", f.word, f.word.replace(/[\\*?\[\]]/g, "\\$&"), ...f.words.split(" ").slice(1)]) }
    Process { id: look; stdout: StdioCollector { onStreamFinished: if (f.word.length > 2) f.files = [...new Set(text.split("\0").slice(0, -1))].filter(p => !Keeper.rows.some(h => p.endsWith("/" + h.name + ".piece"))).slice(0, 300).map(f.file) } }
}
