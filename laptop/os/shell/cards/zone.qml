import QtQuick
import Quickshell
import Quickshell.Io
import ".."
import "../hits.js" as H

// The time zone, found by a city, a country or what people call it. Setting it waits for Super+Y
Card {
    id: c
    title: "Time zone"
    property var all: []; property string now
    readonly property var usual: ["America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Anchorage", "Pacific/Honolulu"]
    readonly property var fits: { const q = H.fold(word.text.trim()); return q ? all.filter(z => z.says.includes(q)).sort((a, b) => b.says.startsWith(q) - a.says.startsWith(q)).slice(0, 7) : usual.map(n => all.find(z => z.zone === n)).filter(Boolean) }
    // Of each line of zone.tab: the country, the zone, and for a country with more than one what part of it is meant
    Process {
        running: true; command: ["sh", "-c", "readlink /etc/localtime; cd /usr/share/zoneinfo && cat iso3166.tab zone.tab"]
        stdout: StdioCollector { onStreamFinished: {
            const lines = text.split("\n"), lands = {}; c.now = lines.shift().replace(/^.*\/zoneinfo\//, "") || "UTC"; const l = []
            for (const [land, second, zone, part] of lines.filter(x => x && x[0] !== "#").map(x => x.split("\t"))) if (!zone) lands[land] = second; else { const city = zone.split("/").pop().replace(/_/g, " "); l.push({ zone, city, where: [lands[land], part].filter(Boolean).join(", "), says: H.fold(city + " " + (lands[land] ?? "") + " " + (part ?? "")) }) }
            c.all = l
        } }
    }
    Entry { id: word; width: parent.width; hint: "A city or a country"; onDone: if (c.fits.length) c.set(c.fits[0].zone) }
    function set(zone) { Quickshell.execDetached(["/usr/bin/os-sys", "timezone", zone]); done() }
    Repeater { model: c.fits; Card.Press { required property var modelData; text: modelData.city; note: modelData.zone === c.now ? "In use" : modelData.where; noteColor: modelData.zone === c.now ? Tokens.ink : Tokens.soft; onPressed: c.set(modelData.zone) } }
    Card.Say { visible: !!c.all.length && !c.fits.length; text: "No zone goes by that name. Try the largest city near you" }
}
