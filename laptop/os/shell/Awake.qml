pragma Singleton
import QtQuick
import Quickshell

// Keeps the screen and the laptop awake for a while: nothing locks, gets dark or sleeps by itself. A closed lid does what it always does. shell.qml holds the surface that says so to the engine
Singleton {
    id: a
    property int hours: 0; property real until: 0      // below 0: until somebody ends it
    readonly property bool on: hours !== 0
    readonly property string says: !on ? "Off" : hours < 0 ? "Until you end it" : "Until " + Qt.formatTime(new Date(until), "h:mm AP")
    function keep(h) { until = Date.now() + h * 3600000; hours = h }
    Timer { running: a.hours > 0; interval: 10000; repeat: true; onTriggered: if (Date.now() >= a.until) a.keep(0) }      // looks at the clock: the time that the laptop slept counts too
}
