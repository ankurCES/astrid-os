import QtQuick
import ".."

// One large value. Its digits are all equally wide, so nothing moves when they change; a point takes less room than a digit, and what belongs to them stands small beside
Item {
    id: f
    property string text; property string unit; property real size: 44; property color color: Tokens.ink; property color soft: Tokens.soft
    readonly property bool number: /^[$+\-–−]?[\d.]|^–$/.test(text)
    readonly property var words: number ? text.match(/[.,:]|[\d$+\-–−]+|[^\d.,:$+\-–−]+/g).concat(unit || []).map(t => t.trim()).filter(Boolean) : [text]
    function sort(t) { return !number ? "word" : /^[.,:]$/.test(t) ? "point" : /^[\d$+\-–−]/.test(t) ? "digits" : "unit" }
    function gap(i) { return i === 0 ? 0 : sort(words[i]) === "unit" ? /^[%°]/.test(words[i]) ? 0.05 : 0.16 : sort(words[i - 1]) === "unit" ? 0.14 : 0 }
    // Smaller only when it would not fit, and by the number of signs, not by which ones
    readonly property real fit: Math.min(size, width / words.reduce((s, t, i) => s + gap(i) + ({ word: 0.42, point: 0.3, digits: 0.56, unit: 0.22 })[sort(t)] * t.length, 0.01))
    implicitHeight: Math.round(size * 1.16); implicitWidth: row.width
    Row {
        id: row
        x: f.number ? -0.05 * f.fit : 0      // the edge of the first digit, not of its cell, stands below the label
        Repeater {
            model: f.words.length
            Item {
                id: one
                required property int index; readonly property string word: f.words[index] ?? ""; readonly property string sort: f.sort(word); readonly property bool large: sort === "digits" || sort === "point"
                width: t.width + f.gap(index) * f.fit - (sort === "point" ? 0.26 * f.fit : 0); height: 1
                Text {
                    id: t
                    x: f.gap(one.index) * f.fit - (one.sort === "point" ? 0.13 * f.fit : 0); y: f.size * 0.94 - baselineOffset
                    text: one.word; textFormat: Text.PlainText; color: one.large || !f.number ? f.color : f.soft
                    width: f.number ? implicitWidth : Math.min(implicitWidth, f.width); elide: f.number ? Text.ElideNone : Text.ElideRight
                    font { family: one.large ? Tokens.mono : Tokens.face; pixelSize: Math.max(1, f.fit * (!f.number ? 0.8 : one.large ? 1 : 0.39)); weight: one.large ? Font.Light : Font.Normal; letterSpacing: one.large ? -0.04 * f.fit : f.number ? 0 : -0.01 * f.fit }
                }
            }
        }
    }
}
