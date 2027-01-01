import QtQuick
import Quickshell
import Quickshell.Bluetooth
import ".."

Card {
    id: c
    title: "Bluetooth"
    readonly property var radio: Bluetooth.defaultAdapter
    readonly property bool on: !!radio?.enabled
    property var picked: null; property string trouble; property bool looking: false
    readonly property var all: on ? [...radio.devices.values] : []
    readonly property var mine: all.filter(d => d.paired).sort((a, b) => b.connected - a.connected || a.name.localeCompare(b.name))
    readonly property var others: looking ? all.filter(d => !d.paired && d.name && !/^([0-9A-F]{2}[-:]){5}/i.test(d.name)).sort((a, b) => a.name.localeCompare(b.name)) : []   // without a name nobody could tell what it is
    Binding { target: c.radio; when: !!c.radio; property: "discovering"; value: c.on && c.looking && c.visible }
    onVisibleChanged: if (!visible) looking = false
    Component.onDestruction: if (radio?.discovering) radio.discovering = false

    function choose(d) {
        if (picked === d && d.paired) { picked = null; return }
        picked = d; trouble = ""
        if (!d.paired) d.pair(); else if (!d.connected) join(d)
    }
    function join(d) { trying = true; d.connect() }
    property bool trying: false
    Connections {
        target: c.picked; ignoreUnknownSignals: true
        function onPairedChanged() { if (c.picked.paired) { c.picked.trusted = true; c.join(c.picked) } }   // trusted: it may connect by itself from now on
        function onPairingChanged() { if (!c.picked.pairing) failed.restart() }
        function onStateChanged() { if (c.picked.state === BluetoothDeviceState.Connected) { c.trying = false; c.trouble = "" } else if (c.trying && c.picked.state === BluetoothDeviceState.Disconnected) { c.trying = false; c.trouble = "It did not answer. Switch it on and bring it closer" } }
    }
    Timer { id: failed; interval: 500; onTriggered: if (c.picked && !c.picked.paired && !c.picked.pairing) c.trouble = "Pairing did not work. Set it to pairing and try again. Things that show a code can not be paired here yet" }   // the word that it is paired may come a moment later

    component Thing: Column {
        id: t
        required property var modelData
        width: parent?.width ?? 0
        Card.Press {
            text: t.modelData.name; noteColor: t.modelData.connected ? Tokens.ink : Tokens.soft; onPressed: c.choose(t.modelData)
            note: t.modelData.pairing ? "Pairing" : t.modelData.state === BluetoothDeviceState.Connecting ? "Connecting" : t.modelData.connected ? "Connected" + (t.modelData.batteryAvailable ? ", battery " + Math.round(t.modelData.battery * 100) + "%" : "") : t.modelData.paired ? "Not connected" : "Pair"
        }
        Card.Say { visible: c.picked === t.modelData && c.trouble; text: c.trouble; color: Tokens.rose; Accessible.role: Accessible.AlertMessage }
        Row {
            visible: c.picked === t.modelData && (t.modelData.paired || t.modelData.pairing); spacing: 10; topPadding: 4; bottomPadding: 10
            Hex { visible: t.modelData.connected; text: "Disconnect"; onPressed: t.modelData.disconnect() }
            Hex { visible: t.modelData.paired; text: "Forget"; onPressed: { c.picked = null; t.modelData.forget() } Accessible.description: "Removes this device" }
            Hex { visible: t.modelData.pairing; text: "Cancel"; onPressed: t.modelData.cancelPair() }
        }
    }

    Card.Press { visible: !!c.radio; text: "Bluetooth"; note: c.radio?.state === BluetoothAdapterState.Blocked ? "Switched off by a key" : c.on ? "On" : "Off"; onPressed: c.radio.enabled = !c.radio.enabled }
    Card.Say { visible: !c.radio; text: "No Bluetooth was found in this computer" }
    Repeater { model: ScriptModel { values: c.mine } Thing { } }
    Card.Press { visible: c.on; text: "Look for devices"; note: c.looking ? "Looking. Press to stop" : ""; onPressed: c.looking = !c.looking }
    Card.Say { visible: c.looking && !c.others.length; text: "Set the device to pairing. It shows up here" }
    Repeater { model: ScriptModel { values: c.others } Thing { } }
}
