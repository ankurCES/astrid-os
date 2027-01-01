pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Notifications
import "hits.js" as H

// Messages from programs: a card for six seconds, then a row in the island until it is answered or put away
Singleton {
    id: n
    readonly property int most: 20
    readonly property var list: server.trackedNotifications.values
    property string fresh: ""; readonly property var newest: fresh ? list[list.length - 1] ?? null : null; property bool near: false
    // Some programs send marks like <b> although this server says that it shows none
    function said(x) { const p = picture(x); if (p) return "Screenshot saved in " + H.flat(p.split("/").slice(-2)[0]) + ", and copied"; return [x.appName === "notify-send" || x.appName === x.summary ? "" : x.appName && Niri.nameOf({ app_id: x.appName }), x.summary, x.body].map(t => H.flat(t.slice(0, 300).replace(/<[^<>]*>/g, ""))).filter(Boolean).join(": ") }
    function main(x) { return x.actions.find(a => a.identifier === "default") ?? x.actions[0] ?? null }
    // The engine says "niri" and not where its picture went
    function picture(x) { return x.appName === "niri" && /^file:\/\/\//.test(x.appIcon) ? decodeURIComponent(x.appIcon.slice(7)) : "" }
    function does(x) { const a = main(x); return picture(x) ? "Opens" : a ? a.identifier === "default" ? "Opens" : a.text : windowOf(x) ? "Goes there" : "Puts it away" }
    function windowOf(x) { const q = (x.desktopEntry || x.appName).toLowerCase(); return Niri.windows.find(w => q && (w.app_id || "").toLowerCase() === q) ?? null }
    function act(x) { const p = picture(x); if (p) { Niri.spawn(["gio", "open", p]); return x.dismiss() } const w = windowOf(x), a = main(x); if (a) a.invoke(); else x.dismiss(); if (w) Niri.go(w.id) }

    NotificationServer {
        id: server
        actionsSupported: true; persistenceSupported: true
        onNotification: x => { if (n.list.length >= n.most) n.list[0].dismiss(); x.tracked = true; n.fresh = n.said(x); six.restart() }
    }
    Timer { id: six; interval: 6000; onTriggered: { if (n.near) return restart(); n.fresh = ""; for (const x of [...n.list]) if (x.transient) x.expire() } }
}
