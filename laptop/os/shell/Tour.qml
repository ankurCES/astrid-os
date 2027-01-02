import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import Quickshell.Wayland

// The first steps, in one small panel. Each goes on when the person has really done it, so nothing has to be read twice. What is already so (a network, a time zone) is not asked. "Tour" in the Line shows them again
Scope {
    id: t
    required property var line; property bool quick: false      // quick: the quick actions are open
    property bool on: false; property string at: "hello"; property bool done: false; property string zone; property var seen: []      // seen: the steps that were there, in their order
    readonly property string folder: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/astrid"
    FileView { path: t.folder + "/first-done"; printErrors: false; onLoadFailed: t.begin() }
    function begin() { clock.running = true; seen = ["hello"]; at = "hello"; done = false; on = true }
    function end() { on = false; Quickshell.execDetached(["sh", "-c", 'mkdir -p "$0" && : > "$0/first-done"', folder]) }
    // needs: whether the step is there at all. did: it is done. keys: what lights up then
    readonly property bool net: Facts.net !== "" && !Facts.portal
    readonly property var steps: [
        { key: "hello", title: "Welcome to Astrid OS", text: "There is no dock and no menu here. Everything starts with Super, the key between Ctrl and Alt. How shall it look?" },
        { key: "wifi", needs: !net, did: net, title: "Connect to Wi-Fi", text: "Choose your network and type its password. With a cable this goes on by itself.", act: ["Choose a network", () => line.openCard("wifi")] },
        { key: "zone", needs: zone === "UTC", did: !!zone && zone !== "UTC", keys: ["Super", "Y"], title: "Set the time", text: "Choose a city near you. Then hold Super+Y for one second: that is how you allow a change to the system. No program can do it for you.", act: ["Choose a city", () => line.openCard("zone")] },
        { key: "open", did: opened, keys: ["Super", "Space"], title: "Open something", text: "Press both keys, type the first letters of a program, such as term, then Enter. Files, settings and questions go in the same line." },
        { key: "names", did: Niri.field?.names ?? false, keys: ["Super"], title: "See what is open", text: "Hold the key for a moment. Everything gets its name and a number, and Super with that number goes there." },
        { key: "quick", did: quick, keys: ["Super", "A"], title: "Sound, light, networks", text: "They are at the top right. Press the keys, or click there." },
        { key: "voice", needs: !!Facts.mic && !Facts.muted, did: spoke, keys: ["Super", "Space"], title: "Or say it", text: "Hold both keys, say \"open Firefox\" in English, and let go. What you say is worked out on this laptop and goes nowhere." },
        { key: "model", needs: Core.up && Core.none, did: Core.ready, title: "Give Astrid a model", text: "Astrid thinks with a model of your choice, for which you need a key of its provider. \"Model\" in the Line does this later too.", act: ["Choose a model", () => line.openCard("model")] },
        { key: "tailnet", needs: net && !Facts.tailnet, did: Facts.tailnet, title: "Reach it from your phone", text: "Tailscale connects your own devices, wherever they are. It needs an account there. A terminal opens with a code for your phone to scan.", act: ["Connect", () => Niri.spawn(["foot", "astrid-first"])] },
        { key: "face", needs: Facts.hasFace && !Facts.knowsFace, did: Facts.knowsFace, keys: ["Super", "Y"], title: "Let your face open the lock", text: "Only the infrared camera looks, and only numbers are kept, on this laptop. Your password always works too.", act: ["Learn my face", () => Facts.face(true)] },
        { key: "end", title: "That is all", text: "Type keys in the Line to see every key, or tour for these steps. Super+W closes a window, Super+L locks." }]
    readonly property var step: steps.find(s => s.key === at)
    property bool opened: false; property bool spoke: false
    onAtChanged: opened = spoke = done = false
    function next() { const i = steps.findIndex(s => s.key === at), n = steps.slice(i + 1).find(s => s.needs ?? true); if (!n) return end(); seen = seen.concat(n.key); at = n.key }
    // Kept for a moment when it is done, so that one sees that it worked. What was so before the step began is no step
    readonly property bool did: on && !!step?.did; onDidChanged: if (did) { done = true; on_.restart() }
    Timer { id: on_; interval: 1100; onTriggered: if (t.on && t.done) t.next() }
    Connections { target: Niri; enabled: t.on && t.at === "open"; function onOpened() { t.opened = true } }
    Connections { target: t.line.voice; enabled: t.on && t.at === "voice"; function onTextChanged() { if (t.line.voice.text.trim()) t.spoke = true } }
    Binding { target: t.line; property: "guided"; value: t.on }
    Process { id: clock; command: ["readlink", "/etc/localtime"]; stdout: StdioCollector { onStreamFinished: t.zone = text.trim().replace(/^.*\/zoneinfo\//, "") || "UTC" } }
    Timer { running: t.on && t.at === "zone"; interval: 1000; repeat: true; onTriggered: clock.running = true }

    LazyLoader {
        active: t.on
        PanelWindow {
            id: win
            screen: Quickshell.screens.find(s => s.name === Niri.output) ?? Quickshell.screens[0]; color: "transparent"; exclusionMode: ExclusionMode.Ignore
            anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.namespace: "astrid-tour"; WlrLayershell.layer: WlrLayer.Top
            readonly property bool narrow: width < 1560      // the Line in the middle would cover the corner below
            readonly property bool first: t.at === "hello"; readonly property bool afar: (Niri.field?.distance ?? 0) > 0; readonly property bool away: afar || first && t.line.open; onAwayChanged: if (!away) Qt.callLater(lead)      // in the middle it would stand behind what the Line shows, and from afar or in the world it would take the keys
            // At the beginning nothing else is there, so Enter works at once. Later the keyboard belongs to what the person tries
            WlrLayershell.keyboardFocus: ["hello", "wifi", "zone"].includes(t.at) && !t.line.open && !afar ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.OnDemand
            mask: Region { item: win.away ? null : box }
            BackgroundEffect.blurRegion: Tokens.glass && !win.away ? pane : null
            Region { id: pane; item: box; radius: 24 }
            readonly property string at: t.at; onAtChanged: Qt.callLater(lead)
            function lead() { (go.visible ? go : act.visible ? act : skip).forceActiveFocus() }
            FocusScope {
                id: box
                focus: true; visible: !win.away; width: win.first ? 460 : 372; height: col.height + 44
                x: win.first ? (parent.width - width) / 2 : win.narrow ? 24 : parent.width - width - 24; y: win.first ? (parent.height - height) / 2 : win.narrow ? 64 : parent.height - height - 24
                component Glide: Behavior { NumberAnimation { duration: 420; easing { type: Easing.BezierSpline; bezierCurve: Tokens.glide } } }
                Glide on x { } Glide on y { } Glide on width { } Glide on height { }
                Accessible.role: Accessible.Pane; Accessible.name: t.step.title + ". " + t.step.text
                Keys.onEscapePressed: t.end(); Keys.onLeftPressed: go_(false); Keys.onRightPressed: go_(true)
                function go_(forward) { Window.activeFocusItem?.nextItemInFocusChain(forward).forceActiveFocus(Qt.TabFocusReason) }
                RectangularShadow { anchors.fill: parent; radius: 24; blur: 44; offset.y: 14; color: Tokens.shadow }
                Rectangle { anchors.fill: parent; radius: 24; color: Tokens.line; border { width: 1; color: t.done ? Tokens.gold : Tokens.edge } Behavior on border.color { ColorAnimation { duration: 180 } } }
                Column {
                    id: col
                    x: 22; y: 22; width: parent.width - 44; spacing: 14
                    Mark { visible: win.first; lit: true }
                    // The keys of this step, as they are on the keyboard. They turn gold when it worked
                    Row {
                        visible: !!t.step.keys; spacing: 8
                        Repeater {
                            model: t.step.keys ?? []
                            Rectangle {
                                required property string modelData
                                width: Math.max(44, cap.implicitWidth + 28); height: 44; radius: 12; color: t.done ? Tokens.gold : Tokens.raise; Behavior on color { ColorAnimation { duration: 180 } }
                                Text { id: cap; anchors.centerIn: parent; text: parent.modelData; color: t.done ? Tokens.on : Tokens.ink; font { family: Tokens.mono; pixelSize: 15 } }
                            }
                        }
                    }
                    Column {
                        width: parent.width; spacing: 6
                        Text { width: parent.width; text: t.step.title; wrapMode: Text.Wrap; color: Tokens.ink; font { family: Tokens.face; pixelSize: win.first ? 26 : 20; weight: Font.Medium; letterSpacing: -.3 } }
                        Text { width: parent.width; text: t.step.text; textFormat: Text.PlainText; wrapMode: Text.Wrap; lineHeight: 1.25; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
                    }
                    Row {
                        visible: win.first; spacing: 8
                        component Look: Hex { id: look; property string name; property string word; property bool mine; text: (mine ? "   " : "") + name; Accessible.name: name + (mine ? ", in use" : ""); onPressed: Quickshell.execDetached(["/usr/lib/astrid/theme"].concat(word.split(" "))); Rectangle { visible: look.mine; anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter } width: 6; height: 6; rotation: 45; color: Tokens.gold } }
                        Look { name: "Dark"; word: "dark"; mine: !Tokens.light } Look { name: "Light"; word: "light"; mine: Tokens.light } Look { name: "Glass"; word: "glass toggle"; mine: Tokens.glass }
                    }
                    Item {
                        width: parent.width; height: 33
                        Row {
                            spacing: 8
                            Hex { id: go; focus: true; visible: win.first || t.at === "end"; lit: true; text: win.first ? "Show me around" : "Done"; onPressed: win.first ? t.next() : t.end() }
                            Hex { id: act; visible: !!t.step.act; lit: true; text: t.step.act?.[0] ?? ""; onPressed: t.step.act[1]() }
                            Hex { id: skip; visible: !win.first && t.at !== "end"; text: "Skip this"; onPressed: t.next() }
                        }
                        Press { visible: t.at !== "end"; anchors { right: parent.right; verticalCenter: parent.verticalCenter } name: "close"; what: "End the tour"; tone: Tokens.faint; onPressed: t.end() }
                    }
                }
                Component.onCompleted: win.lead()
            }
        }
    }
}
