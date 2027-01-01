import QtQuick
import Quickshell
import Quickshell.Networking
import ".."

Card {
    id: c
    title: "Wi-Fi"
    readonly property var device: Networking.devices.values.find(d => d.type === DeviceType.Wifi) ?? null
    readonly property bool portal: Networking.connectivity === NetworkConnectivity.Portal
    property var picked: null; property bool asking: false; property bool tried: false; property string trouble
    // the one in use, then known ones, then by strength in four steps, so that rows do not jump while you choose
    readonly property var nets: Networking.wifiEnabled && device ? [...device.networks.values].filter(n => n.name).sort((a, b) => b.connected - a.connected || b.known - a.known || Math.round(b.signalStrength * 4) - Math.round(a.signalStrength * 4) || a.name.localeCompare(b.name)) : []
    // The first network that comes is the chosen one. Until then nothing is, or Enter would switch off what is being looked for
    property bool came: false; onNetsChanged: if (nets.length && !came) { came = true; Qt.callLater(first) }
    Binding { target: c.device; when: !!c.device; property: "scannerEnabled"; value: c.visible && Networking.wifiEnabled }
    Component.onDestruction: if (device) device.scannerEnabled = false

    function choose(n) {
        if (picked === n && !trouble) { picked = null; asking = false; return }
        picked = n; asking = false; tried = false; trouble = ""
        if (n.connected) return
        if (n.known || n.security === WifiSecurityType.Open || n.security === WifiSecurityType.Owe) join(() => n.connect())
        else if ([WifiSecurityType.WpaPsk, WifiSecurityType.Wpa2Psk, WifiSecurityType.Sae].includes(n.security)) asking = true
        else trouble = "This network asks for more than a password. That is not possible here yet"
    }
    function join(how) { trouble = ""; how(); late.restart() }
    function enter(field) {
        if (field.text.length < 8) { trouble = "A Wi-Fi password has at least 8 characters"; return }
        const word = field.text; field.text = ""; asking = false; tried = true; join(() => picked.connectWithPsk(word))
    }
    Timer { id: late; interval: 40000; onTriggered: if (c.picked && !c.picked.connected) c.trouble = "No answer from this network. Move closer or try again" }   // some refusals are never told
    Connections {
        target: c.picked; ignoreUnknownSignals: true
        function onConnectedChanged() { if (c.picked.connected) { late.stop(); c.trouble = ""; c.asking = false; Networking.checkConnectivity() } }
        function onConnectionFailed(why) {
            late.stop()
            const locked = c.picked.security !== WifiSecurityType.Open && c.picked.security !== WifiSecurityType.Owe
            if (why === ConnectionFailReason.WifiNetworkLost) c.trouble = "This network is out of reach now"
            else if (locked) { c.trouble = why !== ConnectionFailReason.NoSecrets ? "It did not let the computer in. The password may be wrong, or it is too far away" : c.tried || c.picked.known ? "Wrong password" : ""; c.asking = true }
            else c.trouble = "This network did not let the computer in"
        }
    }

    Card.Say { visible: !c.device; text: "No Wi-Fi was found in this computer" }
    Card.Press { visible: c.portal; text: "This network wants you to sign in"; note: "Opens Firefox"; onPressed: Quickshell.execDetached(["niri", "msg", "action", "spawn", "--", "firefox", "http://neverssl.com"]) }
    Card.Say { visible: !!c.device && Networking.wifiEnabled && !c.nets.length; text: "Looking for networks" }
    Repeater {
        model: ScriptModel { values: c.nets }   // keeps the rows, and with them the focus, when the order changes
        Column {
            id: net
            required property var modelData
            readonly property bool open: c.picked === modelData
            width: c.width
            Card.Press {
                text: net.modelData.name
                note: net.modelData.connected ? c.portal ? "Connected, sign in first" : Networking.connectivity === NetworkConnectivity.Limited ? "Connected, no internet" : "Connected"
                    : net.modelData.state === ConnectionState.Connecting ? "Connecting" : (net.modelData.known ? "Known, " : net.modelData.security === WifiSecurityType.Open ? "No password, " : "") + (net.modelData.signalStrength > 0.6 ? "strong" : net.modelData.signalStrength > 0.3 ? "medium" : net.modelData.signalStrength > 0 ? "weak" : "out of reach")
                noteColor: net.modelData.connected ? Tokens.ink : Tokens.soft; onPressed: c.choose(net.modelData)
            }
            Card.Say { visible: net.open && c.trouble; text: c.trouble; color: Tokens.rose; Accessible.role: Accessible.AlertMessage }
            Row {
                visible: net.open && c.asking; spacing: 10; bottomPadding: 10
                onVisibleChanged: if (visible) word.take(); else word.text = ""
                Entry { id: word; width: c.width - show.width - ok.width - 20; secret: !show.lit; hint: "Password for " + net.modelData.name; onDone: c.enter(word) }
                Hex { id: show; text: lit ? "Hide" : "Show"; onPressed: lit = !lit; Accessible.description: "Shows or hides the password" }
                Hex { id: ok; text: "Connect"; onPressed: c.enter(word) }
            }
            Row {
                visible: net.open && (net.modelData.known || net.modelData.connected); spacing: 10; topPadding: 4; bottomPadding: 10
                Hex { visible: net.modelData.connected; text: "Disconnect"; onPressed: net.modelData.disconnect() }
                Hex { text: "Forget"; onPressed: { c.picked = null; net.modelData.forget() } Accessible.description: "Removes this network and its password" }
            }
        }
    }
    Card.Press { activeFocusOnTab: c.came || !Networking.wifiEnabled; text: Networking.wifiEnabled ? "Turn Wi-Fi off" : "Turn Wi-Fi on"; note: Networking.wifiHardwareEnabled ? "" : "Switched off by a key"; onPressed: Networking.wifiEnabled = !Networking.wifiEnabled }
}
