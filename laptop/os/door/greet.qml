//@ pragma ShellId astrid-greet
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Greetd
import Quickshell.Wayland

// The sign-in, run by bin/greeter as the user "greeter". Whenever this ends with anything but 0, a plain text sign-in takes over
ShellRoot {
    id: root
    // the last one who signed in; on a new computer the first person in the list of accounts
    readonly property var all: people.text().split("\n").map(l => l.split(":")).filter(l => /^[1-5]\d{3}$/.test(l[2]) && !/(nologin|false)$/.test(l[6])).map(l => ({ name: l[0], full: l[4].split(",")[0] || l[0] }))
    property string name: last.text().trim() || (all[0]?.name ?? "")
    property string secret; property string said; property int wait
    property bool busy: false; property bool seen: false; property string visit
    settings.watchFiles: false

    FileView { id: last; path: Quickshell.env("XDG_STATE_HOME") + "/last"; blockLoading: true; blockWrites: true; printErrors: false }
    FileView { id: people; path: "/etc/passwd"; blockLoading: true }
    FileView { id: up; path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid-up"; blockWrites: true; preload: false }
    Component.onCompleted: if (!Greetd.available) Qt.exit(1)

    Variants {
        model: Quickshell.screens
        PanelWindow {
            required property ShellScreen modelData
            screen: modelData; color: door.color; exclusionMode: ExclusionMode.Ignore; anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.layer: WlrLayer.Overlay; WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive; WlrLayershell.namespace: "astrid-greet"
            Door {
                id: door
                anchors.fill: parent; theme: "/var/lib/astrid/theme"; signIn: true; people: root.all; name: root.name; said: root.said; busy: root.busy; safe: root.seen; used: root.visit; art: root.art
                onTyping: root.said = ""
                onEntered: (name, password) => { root.said = ""; root.wait = 0; root.busy = true; root.name = name; root.secret = password; if (!rest.running) root.go() }
                onPower: what => ending.exec(["systemctl", what])
                Connections { target: door.Window.window; enabled: !root.seen; function onFrameSwapped() { root.seen = true; up.setText("1") } }    // bin/greeter waits for this
            }
        }
    }

    function go() { Greetd.createSession(name); if (Greetd.state === GreetdState.Inactive) Qt.exit(1) }    // nobody answers there
    function failed(why) { secret = ""; busy = false; said = why; rest.start() }
    // Quickshell takes the answer to its own "cancel" for a sign-in that worked, when the next one starts too soon
    Timer { id: rest; interval: 500; onTriggered: if (root.busy) root.go() }
    Timer { interval: 30000; running: root.busy; onTriggered: Qt.exit(1) }

    Connections {
        target: Greetd
        // ponytail: one password for each sign-in. A second question (a code, a new password) gets an empty answer and fails
        function onAuthMessage(message, error, responseRequired, echoResponse) {
            if (responseRequired) { Greetd.respond(root.secret); root.secret = "" }
            else root.wait = (/^\((\d+)/.exec(message) || [0, root.wait])[1]    // pam_faillock: "(3 minutes left to unlock)"
        }
        function onAuthFailure(message) { root.failed(root.wait ? `Too many wrong passwords. Wait ${root.wait} minute${root.wait > 1 ? "s" : ""}` : "Wrong name or password") }
        // after this kind of error greetd keeps the half-done sign-in, and Quickshell does not cancel it: the next right password would fail too
        function onError(error) { console.warn(error); Greetd.cancelSession(); root.failed("That did not work. Try again") }
        // what niri-session writes belongs into the log, not in orange letters on the way to the desktop
        function onReadyToLaunch() { last.setText(root.name); Greetd.launch(["systemd-cat", "-t", "astrid-session", "niri-session"], ["XDG_SESSION_TYPE=wayland", "XDG_CURRENT_DESKTOP=niri", "XDG_SESSION_DESKTOP=niri"]) }
    }
    // Who else is in this computer already, with the words of the Line
    Process { running: true; command: ["/usr/lib/astrid/uses"]; stdout: SplitParser { onRead: line => { const m = JSON.parse(line); root.visit = [m.visit, m.nobody && "Nobody gets in"].filter(Boolean).join(". ") } } }
    // One of the things that hang behind the windows, made here, as no home can be read yet. Only once the sign-in itself stands
    property var art: null; Process { running: root.seen; command: ["/usr/lib/astrid/wallpaper", "draw"]; stdout: StdioCollector { onStreamFinished: try { root.art = JSON.parse(text) } catch (e) { } } }
    Process { id: ending; onExited: code => { if (code) root.said = "Not possible right now. Someone may still be signed in" } }
}
