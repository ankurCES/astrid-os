import QtQuick
import Quickshell
import Quickshell.Io
import ".."

// The camera: off for everybody, a mirror, and what its picture is like, as far as it says that this can be changed
Card {
    id: c
    title: "Camera"
    property var all: []; property string at: ""
    readonly property var names: ({ brightness: "Brightness", contrast: "Contrast", saturation: "Color", sharpness: "Sharpness", gamma: "Gamma", gain: "Gain", zoom_absolute: "Zoom" })
    function read(text) {
        const l = text.split("\n"); at = l.shift() ?? ""
        all = l.map(x => /^\s*(\w+) 0x\w+ \(int\)\s*: min=(-?\d+) max=(-?\d+) step=(\d+) default=(-?\d+) value=(-?\d+)(?!.*inactive)/.exec(x)).filter(m => m && names[m[1]] && +m[3] > +m[2]).map(m => ({ name: m[1], least: +m[2], most: +m[3], step: +m[4] || 1, first: +m[5], now: +m[6] }))
    }
    // The first camera that is not the infrared one. Asking what it can do takes no picture, and its light stays off
    Process { id: look; running: Facts.eye === "on"; command: ["sh", "-c", 'for d in $(ls -v /sys/class/video4linux); do case "$(cat /sys/class/video4linux/$d/index) $(cat /sys/class/video4linux/$d/name)" in *" IR "*|*nfrared*) ;; 0*) echo /dev/$d; exec v4l2-ctl -d /dev/$d -l;; esac; done']; stdout: StdioCollector { onStreamFinished: c.read(text) } }
    Process { id: sets; property var next: ({}); function go() { const n = Object.keys(next)[0]; if (running || !n) return; const v = next[n]; delete next[n]; exec(["v4l2-ctl", "-d", c.at, "-c", n + "=" + v]) } onExited: go() }

    Card.Press { text: Facts.eye === "on" ? "Turn the camera off" : "Turn the camera on"; note: Facts.eye === "on" ? "For every program, until you turn it on" : "Needs Super+Y"; onPressed: Facts.look(Facts.eye !== "on") }
    Card.Press { visible: Facts.eye === "on" && c.at !== ""; text: "Mirror"; note: "Shows what the camera sees. Nothing is kept"; onPressed: Quickshell.execDetached(["mpv", "--no-config", "--profile=low-latency", "--untimed", "--vf=hflip", "--osc=no", "--title=Mirror", "--wayland-app-id=astrid-mirror", "av://v4l2:" + c.at]) }
    Repeater {
        model: c.all
        Card.Level {
            required property var modelData; property int now: modelData.now; readonly property real span: modelData.most - modelData.least
            text: c.names[modelData.name]; value: (now - modelData.least) / span; note: Math.round(value * 100) + "%"
            onMoved: to => { const m = modelData; now = Math.max(m.least, Math.min(m.most, m.least + Math.round(to * span / m.step) * m.step)); sets.next[m.name] = now; sets.go() }
            onPressed: { now = modelData.first; sets.next[modelData.name] = now; sets.go() }
            Accessible.description: "Enter sets it back"
        }
    }
    Card.Say { text: Facts.eye === "off" ? "No program finds a camera" : Facts.eye === "" ? "This computer has no camera" : Facts.watchers.length ? "Looking now: " + Facts.watchers.join(", ") : "No program uses the camera"; color: Facts.watchers.length ? Tokens.ink : Tokens.soft }
}
