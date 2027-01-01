import QtQuick
import QtMultimedia as Media
import Quickshell
import Quickshell.Io
import ".."

// Camera: what a camera of this computer sees, only while the card stands in the middle and the keeper lets it. Nothing of it is kept, nobody else gets it
Part {
    id: p
    property bool ended: false        // by the held Escape. It stays dark until somebody brings the card to the middle anew
    // The engine has said so. Of a new window `card.how` is only a guess for a moment
    readonly property bool middle: card.eyes; onMiddleChanged: if (!middle) ended = false
    readonly property bool on: !!d.device && middle && !ended
    readonly property var seen: live.item
    implicitHeight: Math.round(width * 9 / 16)
    Accessible.role: Accessible.Graphic; Accessible.name: [label, on ? "What the camera sees" : words.text].filter(Boolean).join(", ")

    Rectangle { anchors.fill: parent; color: Tokens.ground }
    // All of it is made when it may be on, and thrown away after: only to look which cameras there are opens them for a moment
    Loader {
        id: live
        anchors.fill: parent; active: p.on
        sourceComponent: Item {
            readonly property string device: String(eye.cameraDevice?.id ?? ""); readonly property bool ill: !device || eye.error !== 0
            Media.MediaDevices { id: all }
            Media.VideoOutput { id: out; anchors.fill: parent; fillMode: Media.VideoOutput.PreserveAspectFit }
            Media.Camera { id: eye; readonly property var it: all.videoInputs.find(x => String(x.id) === p.d.device); cameraDevice: it; active: !!it }
            Media.CaptureSession { camera: eye; videoOutput: out }
        }
    }
    Part.Say { id: words; visible: !p.on || !!p.seen?.ill; anchors.centerIn: parent; width: Math.min(implicitWidth, p.width - 40); font.pixelSize: 15; text: p.on ? "This camera gives no picture" : p.ended ? "The camera rests" : p.instead || "The camera rests" }
    Part.Say { visible: p.label !== "" && p.on; x: 12; y: 10; text: p.label; color: Tokens.ink; Rectangle { z: -1; x: -8; y: -4; width: parent.width + 16; height: parent.height + 8; radius: 8; color: Tokens.ground } }
    // The keeper says again and again that it may. When it falls silent nothing here would change by itself
    Timer { interval: 5000; repeat: true; running: p.on; onTriggered: p.card.refresh() }
    FileView { path: Quickshell.env("XDG_RUNTIME_DIR") + "/astrid/halted"; watchChanges: true; printErrors: false; onFileChanged: { p.ended = true; calm.restart(); reload() } }
    // Also one that is off just now: with a guest who was put out by it, or in the world, which it closes. Either would turn the camera on. A card that lies elsewhere a second later comes as always
    Timer { id: calm; interval: 1000; onTriggered: if (!p.middle) p.ended = false }
}
