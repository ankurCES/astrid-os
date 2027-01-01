import QtQuick
import Quickshell.Services.Polkit

// A program wants to do something that needs a password: the question and where to type it
Column {
    id: p
    readonly property var flow: agent.item?.flow ?? null
    readonly property bool asking: flow !== null
    readonly property string who: flow?.selectedIdentity?.displayName || flow?.selectedIdentity?.string || "you"
    property int pause: 1000
    spacing: 10; topPadding: 4; bottomPadding: 6

    function take() { answer.take() }
    function refuse() { answer.text = ""; flow?.cancelAuthenticationRequest() }
    onFlowChanged: answer.text = ""

    // Registering is tried once by Quickshell; it fails while the sign-in is not complete or another agent holds the place
    Loader { id: agent; sourceComponent: Component { PolkitAgent {} } }
    Timer { running: !(agent.item?.isRegistered ?? false); interval: p.pause; onTriggered: { p.pause = Math.min(60000, p.pause * 2); agent.active = false; agent.active = true; restart() } }

    component Words: Text { width: p.width; textFormat: Text.PlainText; wrapMode: Text.Wrap; lineHeight: 1.25; color: Tokens.ink; font { family: Tokens.face; pixelSize: 15 } }
    Words { text: p.flow?.message ?? "" }
    Words { text: p.flow?.actionId ?? ""; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 13 } }
    Entry {
        id: answer
        width: p.width; secret: !(p.flow?.responseVisible ?? false); enabled: p.flow?.isResponseRequired ?? false
        hint: /^password/i.test(p.flow?.inputPrompt ?? "Password") ? "Password for " + p.who : p.flow.inputPrompt
        onEnabledChanged: if (enabled && p.visible) take()
        onDone: { const t = text; text = ""; p.flow.submit(t) }
    }
    Words { visible: text !== ""; text: p.flow?.supplementaryMessage || (p.flow?.failed ? "That was not right. Try again" : ""); color: Tokens.rose }
}
