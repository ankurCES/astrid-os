import QtQuick
import Quickshell
import Quickshell.Wayland
import "hits.js" as H

// What the window engine's field needs from the shell: the names of the things while Super is held, and one sentence when a new thing rests at its home or asks for the keyboard, a Flare goes, or Astrid lets go or is stopped. With any other engine Niri.field is null and nothing of this happens
Scope {
    id: f
    required property Line line
    readonly property bool names: (Niri.field?.names ?? false) && Niri.field.distance === 0 && !line.open && !line.asks

    // As many whole words as there is room for, or the last folders of a path, or nothing
    function cut(text, room) {
        const fits = t => met.advanceWidth(t) <= room, words = text.split(" ")
        if (fits(text)) return text
        for (let n = words.length; --n > 0;) { const t = words.slice(0, n).join(" ").replace(/[\s,.:;|·(\-–—]+$/, "") + "…"; if (t.length > 1 && fits(t)) return t }
        for (let t = words[0]; /[\/:@]./.test(t);) if (fits(t = t.replace(/^.*?[\/:@]+/, ""))) return t
        return ""
    }
    readonly property var shown: [].concat(...screens.instances.map(s => s.at ? [s.at.says] : []), ...screens.instances.map(s => s.things.map(t => [t.number, t.name, t.title].filter(Boolean).join(" "))))
    FontMetrics { id: met; font { family: Tokens.face; pixelSize: 14 } }

    // What opens by itself rests at its home, and the closed Line says it once, until the thing is called. It looks a moment later: a program may still call for itself, or turn out to be a dialog, which has no home.
    // After sign-in several come at once and nobody needs to hear of each, so it begins when ten seconds went by without one
    property var came: []; property int about: -1; property string said: ""
    function resting(id) { const at = Niri.field?.flares.find(x => x.things.some(t => t.id === id)); return !at || here(id) || Niri.focused === id ? null : at.things.find(t => t.id === id) }
    function here(id) { return Niri.at?.middle.includes(id) ?? false }
    readonly property bool over: said !== "" && (Notes.fresh !== "" || (about === mine ? held > 0 || here(mine) || !Niri.windows.some(w => w.id === mine) : !resting(about)))
    onOverChanged: Qt.callLater(() => { if (!f.over) return; if (f.line.told === f.said) f.line.told = ""; f.said = "" })
    Connections { target: Niri; function onOpened(id) { if (Niri.awaited(id)) return; if (first.running) first.restart(); else { f.came.push(id); soon.restart() } } }
    Timer { id: first; interval: 10000; running: true }
    Timer {
        id: soon; interval: 400
        onTriggered: {
            const t = f.came.map(f.resting).filter(Boolean).pop(); f.came = []
            if (!t || Notes.fresh || f.line.way || f.line.told !== "" && f.line.told !== f.said) return
            // Said first what this is, and the name cut short: a program can call itself "Your password is needed", or in letters that turn the sentence around
            f.once(t.id, "Ready: " + f.named(t.id) + f.where(t.id))
        }
    }
    function named(id) { const w = Niri.windows.find(w => w.id === id), t = H.flat(w?.title); return H.brief(/^Tests, /.test(t) ? t : Niri.nameOf(w), 24) }      // the tests of a project run in a terminal, and that is not what matters
    // Numbers are those of the present Flare
    function where(id) { const n = Niri.numberOf(id), on = Niri.windows.find(w => w.id === id)?.workspace_id; return n ? ". Super+" + n : on === Niri.here?.id ? "" : ", in " + (H.brief(Niri.workspaces.find(w => w.id === on)?.name, 24) || "another Flare") }
    function once(id, text) { about = id; said = text = text.replace("….", "…"); line.tell(text) }
    // A program that wants the keyboard while somebody types elsewhere only gets a gold line from the engine. After a moment: from what only comes back bin/flares takes it away again
    Connections { target: Niri; function onWanted(id) { asks.id = id; asks.restart() } }
    Timer { id: asks; property int id; interval: 400; onTriggered: if (f.resting(id) && Niri.windows.some(w => w.id === id && w.is_urgent) && !Notes.fresh && !f.line.way) f.once(id, "Asks for you: " + f.named(id) + f.where(id)) }

    // Where Astrid has worked stays in the middle, nothing jumps back by itself. So once she lets go it is said how one gets back.
    // mine: what the person used last, hers: what she had since then. The engine tells who has the keyboard before it tells of a hold, so that counts a moment later
    property int mine: -1; property var hers: []; readonly property int held: Niri.field?.held ?? 0
    function own(id) { return !Niri.at || Niri.at.things.some(t => t.id === id) ? id : Niri.at.middle[0] ?? -1 }       // a dialog belongs to a thing
    Connections { target: Niri; function onFocusedChanged() { mind.restart() } }
    readonly property var guest: Niri.field?.guest ?? null      // whose keys come from outside: what that one brings into the middle, the person here did not use
    Timer { id: mind; interval: 50; onTriggered: if (!f.held && !(f.guest?.state === "works" && f.guest.window !== null && f.own(Niri.focused) === f.own(f.guest.window)) && Niri.focused !== null && !f.hers.includes(Niri.focused)) { f.mine = f.own(Niri.focused); f.hers = [] } }
    Connections { target: f.line; function onBusyChanged() { if (f.line.busy && !f.held) { f.mine = f.own(Niri.last); f.hers = [] } } }
    onHeldChanged: if (held) hers = held === mine ? [] : [...hers.filter(id => id !== held), held]; else Qt.callLater(back)
    function back() {
        if (held || Niri.field?.stopped) return
        const n = Niri.numberOf(mine), one = hers.length === 1, home = Niri.field?.flares.find(x => x.things.some(t => t.id === mine))
        const key = !home || home.deleted || here(mine) ? "" : home.workspace !== Niri.here?.id ? one ? "Super+`" : "" : one ? "Super+Tab" : n ? "Super+" + n : ""
        if (key) once(mine, key + ": back to " + named(mine))
    }

    // If a program of a deleted Flare did not close, the Flare comes back by itself. When the person brings it back it is the present one, and nothing has to be said
    property var gone: []
    readonly property bool stopped: Niri.field?.stopped ?? false
    onStoppedChanged: if (stopped) { line.must("Astrid is stopped"); line.stop() }      // she had only lost the window: what waits to be sent, or a card to put right, would wake her again
    Connections {
        target: Niri
        function onFieldChanged() {
            const flares = Niri.field?.flares ?? [], now = flares.filter(x => x.deleted).map(x => x.workspace), back = flares.find(x => f.gone.includes(x.workspace) && !x.deleted && x.things.length && x.workspace !== Niri.here?.id)
            f.gone = now
            if (back) f.line.must(H.brief(Niri.flareOf(back.workspace), 24) + " did not close, maybe it asks something. Super+Z shows it")
        }
    }

    function flareOn(screen) { const w = Niri.workspaces.find(w => w.is_active && w.output === screen?.name); return w && Niri.field?.flares.find(x => x.workspace === w.id) || null }
    // Whether a program has the whole screen. The engine counts parts of a pixel, the shell does not
    function full(screen) { const at = flareOn(screen); return at !== null && Niri.field.distance === 0 && at.things.some(t => at.middle.includes(t.id) && t.rect.width > screen.width - 1 && t.rect.height > screen.height - 1) }

    // Mapped only while it is needed, so that the rest of the time it costs nothing
    Variants {
        id: screens
        model: Quickshell.screens
        PanelWindow {
            id: win
            required property ShellScreen modelData
            // The number, the name and the title of each thing, and the thing's lower edge on this screen. Those that made room for a wide one stand outside of it
            readonly property var things: !f.names || f.full(modelData) ? [] : (f.flareOn(modelData)?.things ?? []).map((t, i, all) => {
                const windowOf = t => Niri.windows.find(w => w.id === t.id), w = windowOf(t), name = w?.app_id === "astrid-home" ? "" : Niri.nameOf(w), x = Math.max(0, t.rect.x), right = Math.min(modelData.width, t.rect.x + t.rect.width)
                const room = Math.min(400, right - x) - 44 - (t.number ? 19 : 0), title = name && all.some(o => o !== t && Niri.nameOf(windowOf(o)) === name) ? Niri.titleOf(w) : ""
                const own = f.cut(name, room), beside = own && title ? f.cut(title, room - met.advanceWidth(own) - 7) : "", alone = beside ? "" : f.cut(title, room)
                return { number: t.number ?? "", name: alone ? "" : own, title: beside || alone, x: x, right: right, bottom: Math.min(modelData.height - 58, t.rect.y + t.rect.height) }
            }).filter(t => t.right - t.x > 30 && (t.number || t.name || t.title))
            // Who works here from outside, in the corner of that thing, inside the frame that the engine draws around it
            readonly property var at: { const g = f.guest, t = g && g.window !== null && Niri.field.distance === 0 ? f.flareOn(modelData)?.things.find(t => t.id === f.own(g.window)) : null; return t ? { x: Math.max(0, t.rect.x), y: Math.max(0, t.rect.y), says: News.called(g.name, 24) + (g.state === "works" ? " works here" : " waits") } : null }
            screen: modelData; visible: things.length > 0 || at !== null; color: "transparent"; exclusionMode: ExclusionMode.Ignore
            anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.namespace: "astrid-names"; WlrLayershell.layer: WlrLayer.Top
            mask: Region {}
            Rectangle {
                visible: win.at !== null; x: Math.round(win.at?.x ?? 0) + 10; y: Math.round(win.at?.y ?? 0) + 10; width: who.width + 22; height: 28; radius: Tokens.row; color: Tokens.chip
                Text { id: who; x: 11; anchors.verticalCenter: parent.verticalCenter; text: win.at?.says ?? ""; textFormat: Text.PlainText; color: Tokens.gold; font: met.font }
            }
            Repeater {
                model: win.things
                Rectangle {
                    required property var modelData
                    function whole(v) { return Math.round(v * win.devicePixelRatio) / win.devicePixelRatio }
                    x: whole(modelData.x + 10); y: whole(modelData.bottom) - height - 10; width: last.x + last.width + 12; height: 30; radius: Tokens.row; color: Tokens.chip; border { width: 1; color: Tokens.edge } readonly property Item last: title.text ? title : name.text ? name : number
                    component Word: Text { textFormat: Text.PlainText; font: met.font; anchors.baseline: number.baseline }
                    Text { id: number; x: 12; anchors.verticalCenter: parent.verticalCenter; text: modelData.number; color: Tokens.gold; font { family: Tokens.mono; pixelSize: 14 } }
                    Word { id: name; x: number.text ? 31 : 12; text: modelData.name; color: Tokens.ink }
                    Word { id: title; x: name.text ? name.x + name.width + 7 : name.x; text: modelData.title; color: name.text ? Tokens.soft : Tokens.ink }
                }
            }
        }
    }
}
