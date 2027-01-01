pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "hits.js" as H

// Windows, workspaces and shared screens as niri tells them, and what niri can be asked to do
Singleton {
    id: n
    property var windows: []; property var workspaces: []; property var casts: []
    property var focused: null; property var last: null     // the window with the keyboard now, and before the Line took it
    property var field: null      // where every thing stands, its number, and whether Super is held. Only Astrid's own engine says it
    signal opened(id: int)        // a window that was not there before
    signal wanted(id: int); signal photographed(pid: int); signal free(); signal loaded()        // a window asked for the keyboard and did not get it; a program took a picture of the screen; the person's own key for hands free; the settings were read anew
    readonly property var here: workspaces.find(w => w.is_focused) ?? null
    readonly property string output: here?.output ?? ""
    property var waiting: []; property int pause: 500
    onFocusedChanged: if (focused !== null) last = focused

    function act(name, args) { waiting.push(JSON.stringify({ Action: { [name]: args || {} } }) + "\n"); if (orders.connected) send(); else orders.connected = true }
    function send() { while (waiting.length) orders.write(waiting.shift()); orders.flush() }
    // Through niri a program gets a place of its own and stays when the shell restarts
    function spawn(command) { if (events.connected) act("Spawn", { command: command }); else Quickshell.execDetached(command) }
    function change(id, what) { windows = windows.map(w => w.id === id ? Object.assign({}, w, what) : w) }
    // What a program is called, whatever its window says
    // What a program is called. There are two entries for the terminal, ours and its own, and Quickshell takes now the one and now the other
    function programOf(id) { return /^foot(client)?$/.test(id) ? "Terminal" : H.flat(DesktopEntries.heuristicLookup(id)?.name) }
    function nameOf(w) { const id = H.flat(w?.app_id); return /^astrid-(piece|sheet|home)$/.test(id) && H.flat(w.title?.split("\n")[0]) || id && programOf(id) || id.replace(/^\w+(\.[\w-]+)+\.(?=\w+$)/, "") || H.flat(w?.title) || "A program" }
    // Its title without the program's own name at the end. Two windows of one program are told apart by it
    function titleOf(w) { const all = H.flat(w?.title).slice(0, 300).split(/\s+[-—–|·]\s+/); if (H.fold(all[all.length - 1]).includes(H.fold(nameOf(w)))) all.pop(); return all.join(" - ") }
    readonly property var at: field?.flares.find(x => x.workspace === here?.id) ?? null      // the Flare with the keyboard
    function numberOf(id) { return at?.things.find(t => t.id === id)?.number ?? 0 }
    // Flares are workspaces. What one is called: its own name, or else the program in its middle, or any other one that is open there
    function flareOf(id) { const at = field?.flares.find(x => x.workspace === id), t = at?.middle[0] ?? at?.things[0]?.id; return H.flat(workspaces.find(w => w.id === id)?.name) || (t ? nameOf(windows.find(w => w.id === t)) : "") }
    // niri refuses a name that another one has, without a word. So whoever gives one looks first: the other one's name, or nothing
    function taken(name, id) { return H.flat(workspaces.find(w => w.id !== id && w.name && H.fold(H.flat(w.name)) === H.fold(name))?.name) }
    function rename(id, name) {
        if (!name) return act("UnsetWorkspaceName", { reference: { Id: id } })
        // Large and small letters are the same to niri, even in a Flare's own name. So "Harbor" replaces "harbor" by way of a name with a space
        if (H.fold(workspaces.find(w => w.id === id)?.name) === H.fold(name)) act("SetWorkspaceName", { name: name + " ", workspace: { Id: id } })
        act("SetWorkspaceName", { name: name, workspace: { Id: id } })
    }
    // Who goes somewhere from afar wants to be there, with the keys
    function near() { for (let n = field?.distance ?? 0; n > 0; n--) act("Field", { what: "closer" }) }
    function visit(id) { act("FocusWorkspace", { reference: { Id: id } }); near() }
    function go(id) { act("FocusWindow", { id: id }); near() }
    // An outline of bin/flares, or a program that goes into one: that was open before, and is no news
    function awaited(id) { const w = windows.find(w => w.id === id), name = nameOf(w); return w?.app_id === "astrid-home" || windows.some(x => x.app_id === "astrid-home" && nameOf(x).startsWith(name)) }
    // A Flare without anything in it looks as if everything were gone
    readonly property string elsewhere: {
        if (!at || at.things.length || field.distance) return ""
        const full = workspaces.filter(w => w.output === output && field.flares.some(x => x.workspace === w.id && x.things.length)).sort((a, b) => a.idx - b.idx), up = full.filter(w => w.idx < here.idx), next = up.pop() ?? full[0]
        return next ? "Nothing is open here. Super+Page " + (next.idx < here.idx ? "Up" : "Down") + " goes back to " + flareOf(next.id).slice(0, 24) : ""
    }
    function heard(name, e) {
        if (name === "WindowsChanged") { windows = e.windows; focused = e.windows.find(w => w.is_focused)?.id ?? null }
        else if (name === "WindowOpenedOrChanged") { const rest = windows.filter(w => w.id !== e.window.id), fresh = rest.length === windows.length; windows = rest.concat(e.window); if (e.window.is_focused) focused = e.window.id; if (fresh) opened(e.window.id) }
        else if (name === "WindowClosed") { windows = windows.filter(w => w.id !== e.id); if (focused === e.id) focused = null; if (last === e.id) last = null }
        else if (name === "WindowFocusChanged") focused = e.id
        else if (name === "WindowFocusTimestampChanged") change(e.id, { focus_timestamp: e.focus_timestamp })
        else if (name === "WorkspacesChanged") workspaces = e.workspaces
        else if (name === "WorkspaceActivated") { const on = workspaces.find(w => w.id === e.id)?.output; workspaces = workspaces.map(w => Object.assign({}, w, { is_active: w.output === on ? w.id === e.id : w.is_active, is_focused: e.focused ? w.id === e.id : w.is_focused })) }
        else if (name === "WindowUrgencyChanged") { change(e.id, { is_urgent: e.urgent }); if (e.urgent) wanted(e.id) }
        else if (name === "ScreenTaken") photographed(e.pid)
        else if (name === "HandsFree") free()
        else if (name === "FieldChanged") field = e
        else if (name === "ConfigLoaded") { if (!e.failed) loaded() }
        else if (name === "CastsChanged") casts = e.casts
        else if (name === "CastStartedOrChanged") casts = casts.filter(c => c.stream_id !== e.cast.stream_id).concat(e.cast)
        else if (name === "CastStopped") casts = casts.filter(c => c.stream_id !== e.stream_id)
    }
    Socket {
        id: events
        path: Quickshell.env("NIRI_SOCKET") || ""; connected: true
        parser: SplitParser { onRead: line => { const m = JSON.parse(line), name = Object.keys(m)[0]; if (name !== "Ok" && name !== "Err") n.heard(name, m[name]) } }
        onConnectedChanged: if (connected) { n.pause = 500; write("\"EventStream\"\n"); flush() } else { n.windows = []; n.casts = []; n.focused = n.field = null }
    }
    Timer { running: events.path !== "" && !events.connected; repeat: true; interval: n.pause; onTriggered: { n.pause = Math.min(60000, n.pause * 2); events.connected = true } }
    // niri reads nothing more on the connection with the events, so orders have their own
    Socket { id: orders; path: events.path; onConnectedChanged: if (connected) n.send() }
}
