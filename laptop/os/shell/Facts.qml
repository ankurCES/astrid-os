pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import Quickshell.Services.Pipewire
import Quickshell.Services.UPower
import Quickshell.Wayland
import "hits.js" as H

// Time, network, battery, what listens or watches, and the level that shows for a moment
Singleton {
    id: f
    property bool open: false                     // the Line
    property real level: -1; property string shown      // 0 to 1 while it shows, and what it is
    readonly property date now: clock.date; readonly property string time: Qt.formatTime(now, "h:mm AP")

    readonly property var up: Networking.devices.values.filter(d => d.connected)
    readonly property string net: H.flat(up.map(d => d.type === DeviceType.Wifi ? d.networks.values.find(x => x.connected)?.name ?? "" : "Cable").filter(Boolean)[0])
    readonly property bool tailnet: /fd7a115ca1e0.* tailscale0$/m.test(addresses.text())     // Tailscale's own address range; `tailscale down` takes it off
    readonly property string portal: Networking.connectivity === NetworkConnectivity.Portal ? net : ""      // the network that has a page to sign in on
    readonly property string network: (net || "Not connected") + (portal ? ", asks you to sign in" : "") + (tailnet ? ", tailnet on" : "")

    readonly property var cell: UPower.displayDevice; readonly property bool fills: cell?.ready && cell.isPresent && cell.state !== UPowerDeviceState.Discharging
    readonly property string battery: {
        if (!cell?.ready) return "Battery unknown"
        if (!cell.isPresent) return "Plugged in"
        const s = cell.state, t = s === UPowerDeviceState.Charging ? cell.timeToFull : s === UPowerDeviceState.Discharging ? cell.timeToEmpty : 0, h = Math.round(t / 3600), m = Math.round(t / 60)
        const left = t <= 0 ? "" : m < 60 ? m + (m === 1 ? " minute" : " minutes") : h + (h === 1 ? " hour" : " hours")
        return "Battery " + Math.round(cell.percentage * 100) + "%" + (s === UPowerDeviceState.Charging ? left ? ", full in " + left : ", charging" : s === UPowerDeviceState.Discharging ? left && ", " + left : ", plugged in")
    }

    // Who sees and hears this computer. PipeWire names its programs, by the device they take from, whatever they say they are; niri those that take the screen; the kernel all others: uses
    readonly property var links: Pipewire.linkGroups.values
    // For a program that records sound, a sink or another program as the source is sound from this computer, everything else counts as a microphone
    readonly property var ears: links.filter(g => [PwNodeType.AudioSource, PwNodeType.AudioDuplex].includes(g.source?.type) || g.target?.type === PwNodeType.AudioInStream && ![PwNodeType.AudioSink, PwNodeType.AudioOutStream].includes(g.source?.type))
    readonly property var eyes: links.filter(g => g.source?.type === PwNodeType.VideoSource)
    readonly property bool paged: guests.some(g => g.kind === "page"); property bool visited: true; onPagedChanged: { if (paged) visited = true; gone.restart() }
    Timer { id: gone; interval: 2000; running: true; onTriggered: f.visited = f.paged }
    // While somebody looks through the page, and until its picture has ended, and after a start until bin/uses can have answered, that is said with a name (visit): not a second time as what the door's own helper (door/out/eye.py) records
    // Niri and PipeWire do not say it at the same moment, so one that nobody takes yet, or any more, does not count then either
    readonly property var casts: Niri.casts.filter(c => c.is_active && !(visited && c.pw_node_id && links.every(g => g.source?.id !== c.pw_node_id || g.target?.name === "astrid-eye")))
    readonly property var views: links.filter(g => casts.some(c => c.pw_node_id === g.source?.id))
    readonly property int filmer: casts.find(c => c.pid)?.pid ?? 0
    readonly property int filmers: new Set(casts.map(c => c.pid || "stream " + c.stream_id)).size
    // Something plays: the sound of a program goes to a device. One that stands still, or fell asleep so (Init), does not count. One that is not known yet (Unlinked) does
    readonly property var players: links.filter(g => g.source?.type === PwNodeType.AudioOutStream && g.target?.type !== PwNodeType.AudioInStream)
    readonly property bool plays: !Pipewire.ready || players.some(g => ![PwLinkState.Init, PwLinkState.Paused, PwLinkState.Error].includes(g.state))
    readonly property var mic: Pipewire.defaultAudioSource; readonly property bool muted: mic?.ready && mic.audio?.muted || false
    property var direct: ({ camera: [], microphone: [], guests: [], visit: "", missing: ["page"] })
    // Short whatever a program calls itself, so that no name pushes the rest of the sentence out of sight
    readonly property string unknown: "a program"
    function called(names) { return names.map(t => H.brief(t, 24) || unknown) }
    function known(names) { return called(names.map(t => { t = H.flat(t); return t && Niri.programOf(t) || t })) }
    function takers(groups) { return called(groups.filter(g => g.state === PwLinkState.Active).map(g => g.target?.ready ? g.target.properties["application.name"] || g.target.description || g.target.name : "")) }
    // Each one shows for three seconds more, or nobody would see who took only one picture
    component Use: Scope {
        id: use
        property var now: []; property var names: []; property var left: ({}); property int stay: 3000      // left: when each one stopped, stay: how long it shows after that, but not after a held Escape: that has ended it
        function look() {
            const t = Date.now(), all = new Set(now); for (const n of now) delete left[n]
            for (const n of names) if (!now.includes(n) && t - (left[n] = left[n] ?? t) < (Niri.field?.stopped ? 0 : stay)) all.add(n)
            if (all.size > 1 && !(now.length > 1 && now.includes(f.unknown))) all.delete(f.unknown)      // alone it can mean that the name is not known yet, or not any more
            names = [...all]; for (const n in left) if (!all.has(n)) delete left[n]
            if (names.some(n => !now.includes(n))) later.restart()
        }
        onNowChanged: look()
        Timer { id: later; interval: 500; onTriggered: use.look() }
    }
    Use { id: screen; now: { const t = f.takers(f.views).concat(f.filmer ? f.known([comm.text()]) : []); return t.length < f.filmers ? t.concat(f.unknown) : t } }
    Use { id: camera; now: f.takers(f.eyes).concat(f.known(f.direct.camera)) }
    Use { id: photos }
    Use { id: microphone; now: f.takers(f.ears).concat(f.known(f.direct.microphone)) }
    readonly property var listeners: microphone.names; readonly property var watchers: camera.names
    // The face that opens the lock (face/faced.py). known: there is one. hasFace: there is a camera for it
    FileView { id: faces; path: "/run/astrid-face/ready"; watchChanges: true; printErrors: false; onFileChanged: reload() }
    readonly property bool hasFace: faces.text().trim() !== ""; readonly property bool knowsFace: /:/.test(faces.text()); function face(on) { Quickshell.execDetached(["/usr/bin/os-sys", "face", on ? "on" : "off"]) }
    // Faces that the lock did not know: {all, new, at}. new: not looked at yet. Only the count is here, the faces come after Super+Y (cards/tries.qml)
    FileView { id: tried; path: "/run/astrid-face/tries"; watchChanges: true; printErrors: false; onFileChanged: reload() }
    readonly property var tries: { try { return JSON.parse(tried.text())[Quickshell.env("XDG_RUNTIME_DIR").split("/").pop()] ?? null } catch (e) { return null } }
    // The camera off for every program, by root's helper (root/camera). On again only after Super+Y, or a program could do it
    readonly property string eye: direct.eye ?? ""; function look(on) { Quickshell.execDetached(["/usr/bin/os-sys", "camera", on ? "on" : "off"]) }
    readonly property string used: {
        const on = [camera.names.length ? "camera" : "", microphone.names.length ? "microphone" : ""].filter(Boolean).join(" and ")
        const all = [screen.names.length ? "screen shared" : photos.names.length ? "screen photographed" : "", on && on + " on"].filter(Boolean).join(", "); return all && all[0].toUpperCase() + all.slice(1)
    }
    readonly property string live: { const who = [...new Set(screen.names.concat(photos.names, camera.names, microphone.names))].sort((a, b) => (a === unknown) - (b === unknown)); return used && used + " (" + who[0] + (who.length > 1 ? " and " + (who.length - 1) + " more" : "") + ")" }

    // Who else is in this computer, as bin/uses counts and says it. Not in `used`, which holds back the news: a shell can stay open all day. nobody: everybody was put out, and nobody gets in
    readonly property var guests: direct.guests; readonly property string visit: direct.visit; readonly property string nobody: direct.nobody ?? ""
    // The same for the world above the Flares. That nobody else is here may be said only when every way in was counted, and then nobody needs to change this line
    readonly property string inside: nobody ? "Nobody gets in until you say so" : visit || (!direct.missing.length ? "Nobody else is in this computer" : direct.missing.includes("page") || screen.names.length ? "" : "Nobody else sees this screen")
    // The page shows no picture that this laptop does not show: for each visit that stands in the sentence the door is told so, again and again. One word holds for 5 seconds. Behind the lock only the lock says it: a page would get an answer before the door has heard that it is locked
    Timer { interval: 2000; repeat: true; triggeredOnStart: true; running: f.paged; onTriggered: { if (!Keeper.locked()) for (const g of f.guests) if (g.kind === "page") for (const id of String(g.id ?? "").split(" ").filter(Boolean)) Keeper.ask({ do: "seen", id }, () => {}, 1500, "/run/astrid/door/door.sock") } }
    // One minute before the lock (astrid-idle.service) the door is told, for whoever looks or works there: what they do is no sign of the person here. It is always on: one that begins with the guest would count from there. A film holds it back as it does the lock
    IdleMonitor { id: still; timeout: 540; respectInhibitors: true }
    readonly property bool locks: still.isIdle && paged; onLocksChanged: if (locks && !Keeper.locked()) Keeper.ask({ do: "locks" }, () => {}, 1500, "/run/astrid/door/door.sock")
    // Puts this one out, if it has an "id": a shell by ending its sessions, a visit on the page by asking the door. All others end only with the held Escape
    function out(g) {
        const ids = String(g.id ?? "").split(" ").filter(Boolean); if (!ids.length) return
        if (g.kind === "shell") return Niri.spawn(["loginctl", "terminate-session", ...ids])
        for (const id of ids) Keeper.ask({ do: "end", id }, r => Keeper.said(r.error ? H.flat(r.error) : News.called(g.name, 40) + " is out", !!r.error), 5000, "/run/astrid/door/door.sock")
    }
    // What hangs behind the windows, and what they chose. bin/wallpaper writes both
    readonly property var wall: { const c = parsed(chosen.text()), h = parsed(hangs.text()); return { on: c?.on !== false, stays: !!c?.stay, name: H.flat(h?.name), all: Array.isArray(h?.all) ? h.all.map(n => H.flat(n)) : [] } }
    FileView { id: chosen; path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/astrid/wallpaper.json"; watchChanges: true; printErrors: false; onFileChanged: reload() }
    FileView { id: hangs; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/wallpaper.json"; watchChanges: true; printErrors: false; onFileChanged: reload() }
    function hang(...words) { Quickshell.execDetached(["/usr/lib/astrid/wallpaper", ...words]) }
    // The way in from outside for the person's own devices (door/out). door: its page is open; allowed: who was let in, and has been unlocked for; asker: who asks now. The first two are root's files, the last one the door's
    property bool door: false; property var allowed: []; property var asker: null
    function parsed(t) { try { return JSON.parse(t) } catch (e) { return null } }
    FileView { path: "/etc/astrid/door"; watchChanges: true; printErrors: false; onFileChanged: reload(); onLoaded: f.door = true; onLoadFailed: f.door = false }
    FileView { path: "/home/.astrid-guests/guests.json"; watchChanges: true; printErrors: false; onFileChanged: reload(); onLoaded: { const l = f.parsed(text()); f.allowed = (Array.isArray(l) ? l : []).filter(g => g?.counts === true).map(g => ({ id: String(g.id), name: News.called(g.name, 24), since: Number(g.since) || 0, ask: g.ask === true, work: g.work === true })) } onLoadFailed: f.allowed = [] }
    FileView { path: "/run/astrid/door/who.json"; watchChanges: true; printErrors: false; onFileChanged: reload(); onLoaded: { const a = f.parsed(text())?.asks; f.asker = /^\d{4}$/.test(a?.digits) ? { id: String(a.id), name: News.called(a.name, 24), digits: [...a.digits].join(" ") } : null } onLoadFailed: f.asker = null }
    signal tells(text: string)      // once, and it has to be seen
    function counted(m) { const was = direct.nobody; direct = Object.assign({}, direct, m); if (m.nobody && was === "") tells(m.nobody); const now = [m.away && "While you were away: " + m.away, m.lets].filter(Boolean).join(". "); if (now) tells(now) }      // lets: who can get in since when, for a week after it was let in

    // Single pictures of the screen, also in a loop: only our engine tells of them, once a second. When Astrid looks the Line has said so already.
    // Who comes back within half a minute is shown for three seconds longer than it was away, or the sentence of a program that looks every few seconds would come and go for ever
    property var last: ({})
    function photo(pid, said) { if (said && /\/astrid\.service$/m.test(read("/proc/" + pid + "/cgroup"))) return; const who = known([read("/proc/" + pid + "/comm")]), at = Date.now(), away = last.who === who[0] ? at - last.at : 30000; last = { who: who[0], at }; photos.stay = away < 30000 ? away + 3000 : 3000; photos.now = who; photos.now = [] }
    function read(path) { one.path = path; one.reload(); return one.text() }
    FileView { id: one; blockAllReads: true; printErrors: false }

    // Before it is ready it tells a 0 and then a level, as if somebody had changed it
    readonly property var sound: Pipewire.defaultAudioSink?.ready ? Pipewire.defaultAudioSink.audio : null
    readonly property real volume: sound ? sound.muted ? 0 : sound.volume : -1
    property real before: -1
    onVolumeChanged: { if (before >= 0 && volume >= 0) show(volume, sound.muted ? "Muted" : "Volume"); before = volume }

    function show(v, what) { shown = what === "Muted" ? what : what + " " + Math.round(v * 100) + "%"; level = Math.max(0, Math.min(1, v)); moment.restart() }
    function brightness() { light.running = true }
    onOpenChanged: if (open) addresses.reload()

    PwObjectTracker { objects: [Pipewire.defaultAudioSink, f.mic, ...f.players].concat(...[f.ears, f.eyes, f.views].map(l => l.concat(l.map(g => g.target)))).filter(Boolean) }
    FileView { id: comm; path: f.filmer ? "/proc/" + f.filmer + "/comm" : ""; blockLoading: true; printErrors: false }
    Process { id: uses; command: ["/usr/lib/astrid/uses"]; running: true; stdout: SplitParser { onRead: line => f.counted(JSON.parse(line)) } onExited: { f.direct = Object.assign({}, f.direct, { missing: ["page"] }); again.start() } }
    Timer { id: again; interval: 1000; onTriggered: uses.running = true }
    SystemClock { id: clock; precision: SystemClock.Minutes }
    FileView { id: addresses; path: "/proc/net/if_inet6"; printErrors: false }
    Timer { id: moment; interval: 1200; onTriggered: f.level = -1 }
    Process { id: light; command: ["/usr/lib/astrid/light", "get"]; stdout: StdioCollector { onStreamFinished: { const p = parseInt(text); if (p >= 0) f.show(p / 100, "Brightness") } } }
}
