import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
import ".."

Card {
    id: c
    title: "Sound"
    readonly property var nodes: Pipewire.nodes.values.filter(n => n.audio)
    readonly property var outs: nodes.filter(n => n.type === PwNodeType.AudioSink || n.type === PwNodeType.AudioDuplex)
    readonly property var ins: nodes.filter(n => n.type === PwNodeType.AudioSource || n.type === PwNodeType.AudioDuplex)
    readonly property var playing: nodes.filter(n => n.type === PwNodeType.AudioOutStream)
    PwObjectTracker { objects: c.nodes }   // volumes are only true for what is tracked
    function called(n) { return !n ? "" : (/pci-/.test(n.name) && n.nickname) || n.description || n.nickname || n.name }   // built-in ones carry the chip's name in front of "Speaker"
    function who(n) { return n.properties["application.name"] || called(n) }

    component Loud: Card.Level {
        property var node
        value: node?.audio?.volume ?? 0; off: !!node?.audio?.muted; note: (off ? "Muted, " : "") + Math.round(value * 100) + "%"
        onMoved: to => { if (!node?.audio) return; if (to > value) node.audio.muted = false; node.audio.volume = to }
        onPressed: if (node?.audio) node.audio.muted = !node.audio.muted
        Accessible.description: "Enter mutes"
    }
    component Pick: Column {   // where sound goes or comes from, when there is more than one
        id: p
        property var from: []; property var now; signal chosen(var node)
        width: parent?.width ?? 0; visible: from.length > 1
        Repeater { model: ScriptModel { values: p.from } Card.Press { required property var modelData; text: c.called(modelData); note: modelData === p.now ? "In use" : ""; noteColor: Tokens.ink; onPressed: p.chosen(modelData) } }
    }

    Card.Say { visible: !Pipewire.ready; text: "Sound is not running" }
    Loud { visible: !!node; node: Pipewire.defaultAudioSink; text: "Volume" + (c.outs.length === 1 ? ", " + c.called(node) : "") }
    Pick { from: c.outs; now: Pipewire.defaultAudioSink; onChosen: node => Pipewire.preferredDefaultAudioSink = node }
    Loud { visible: !!node; node: Pipewire.defaultAudioSource; text: "Microphone" + (c.ins.length === 1 ? ", " + c.called(node) : "") }
    Pick { from: c.ins; now: Pipewire.defaultAudioSource; onChosen: node => Pipewire.preferredDefaultAudioSource = node }
    Card.Say { visible: Pipewire.ready; text: Facts.listeners.length ? "Listening now: " + Facts.listeners.join(", ") : "No program listens to the microphone"; color: Facts.listeners.length ? Tokens.ink : Tokens.soft }
    Repeater { model: ScriptModel { values: c.playing } Loud { required property var modelData; node: modelData; text: c.who(modelData) } }
}
