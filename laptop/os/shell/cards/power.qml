import QtQuick
import Quickshell.Io
import Quickshell.Services.UPower
import ".."

Card {
    id: c
    title: "Power"
    readonly property var cell: UPower.displayDevice
    readonly property bool has: !!cell?.ready && cell.isPresent
    readonly property var pack: UPower.devices.values.find(d => d.isLaptopBattery && d.healthSupported) ?? null     // the display device has no health of its own
    readonly property bool filling: cell?.state === UPowerDeviceState.Charging
    property string limit; property string path; property string chip; property bool refused: false
    function time(s) { const m = Math.round(s / 60), h = Math.floor(m / 60); return (h ? h + (h > 1 ? " hours " : " hour ") : "") + m % 60 + (m % 60 === 1 ? " minute" : " minutes") }
    onVisibleChanged: if (visible) look.running = true
    // Read from sysfs, which does not wake the chip; asking the driver would
    Process {
        id: look
        running: true; command: ["sh", "-c", "for b in /sys/class/power_supply/BAT*/charge_control_end_threshold; do [ -r $b ] && echo limit $(cat $b) ${b%/*}; done; for d in /sys/bus/pci/devices/*; do read v < $d/vendor; read k < $d/class; case $v$k in 0x10de0x03*) echo chip $(cat $d/power/runtime_status);; esac; done"]
        stdout: StdioCollector { onStreamFinished: { for (const l of text.split("\n")) { const w = l.split(" "); if (w[0] === "limit") { c.limit = w[1]; c.path = w[2] } else if (w[0] === "chip") c.chip = w[1] } } }
    }
    Process { id: set; onExited: code => { c.refused = code !== 0; look.running = true } }

    Card.Say { visible: !c.has; text: "No battery was found" }
    Column {
        visible: c.has; width: parent.width; bottomPadding: 8
        Text { text: Math.round((c.cell?.percentage ?? 0) * 100) + "%"; textFormat: Text.PlainText; color: Tokens.ink; font { family: Tokens.mono; pixelSize: 44; letterSpacing: -1.8 } }
        Card.Say { text: c.filling ? c.cell.timeToFull > 0 ? "Full in " + c.time(c.cell.timeToFull) : "Charging" : c.cell?.state === UPowerDeviceState.Discharging ? c.cell.timeToEmpty > 0 ? c.time(c.cell.timeToEmpty) + " left" : "On battery" : "Plugged in" }
    }
    Hit { visible: c.has && c.cell.changeRate > 0.1; x: -10; width: parent.width + 20; text: c.filling ? "Charges with" : "Uses now"; note: c.has ? c.cell.changeRate.toFixed(1) + " watts" : "" }
    Hit { visible: !!c.pack; x: -10; width: parent.width + 20; text: "Battery health"; note: c.pack ? Math.round(c.pack.healthPercentage) + "% of what it held when new" : "" }
    Repeater {
        model: [[PowerProfile.PowerSaver, "Save power", "Longest on battery"], [PowerProfile.Balanced, "Balanced", "For most things"], [PowerProfile.Performance, "Performance", "Fastest, warm and loud"]]
        Card.Press { required property var modelData; visible: modelData[0] !== PowerProfile.Performance || PowerProfiles.hasPerformanceProfile; text: modelData[1]; note: PowerProfiles.profile === modelData[0] ? "In use" : modelData[2]; noteColor: PowerProfiles.profile === modelData[0] ? Tokens.ink : Tokens.soft; onPressed: PowerProfiles.profile = modelData[0] }
    }
    Card.Press {
        visible: c.limit; text: "Charge limit"; note: c.limit < 100 ? "Stops at " + c.limit + "%, better for the battery" : "Charges to 100%"
        onPressed: set.exec(["busctl", "call", "org.freedesktop.UPower", "/org/freedesktop/UPower/devices/battery_" + c.path.replace(/.*\//, ""), "org.freedesktop.UPower.Device", "EnableChargeThreshold", "b", c.limit < 100 ? "false" : "true"])
    }
    Card.Say { visible: c.refused; text: "This computer did not take the limit"; color: Tokens.rose; Accessible.role: Accessible.AlertMessage }
    Hit { visible: c.chip; x: -10; width: parent.width + 20; text: "NVIDIA graphics chip"; note: c.chip === "suspended" ? "Asleep" : "Awake, uses more power" }
}
