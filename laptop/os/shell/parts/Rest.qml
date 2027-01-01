import QtQuick
import Quickshell
import ".."
import "../hits.js" as H

// A card at rest: the first part twice as large, the others as calm rows, only whole ones. Drawn by the engine at 0.57 to 0.40, and nothing in it can be pressed
Item {
    id: r
    property var card; property bool small: false      // drawn below a half: the title and the first figure only
    readonly property bool all: col.height <= height
    readonly property real room: all && !Array.from(col.children).some(i => i.beyond > 0) ? height : height - 36
    Column {
        id: col
        width: r.width
        Repeater {
            model: ScriptModel { values: r.card.resting }
            Item {
                id: s
                required property string modelData; required property int index
                property string name: modelData; property var d: ({ part: "" }); property string is; property string why; readonly property bool rest: true; readonly property bool first: r.card.lead === name
                readonly property bool fits: !visible || y + height <= r.room + 1 && (!r.small || first)
                visible: first || label !== "" || !(d.wait || rows !== null && !d.rows?.length)       // "Nothing there", and nobody knows what: only in the middle
                width: r.width; height: box.height; opacity: fits ? 1 : 0
                Component.onCompleted: r.card.enter(s); Component.onDestruction: r.card?.leave(s)
                readonly property string instead: d.instead || (d.wait ? "–" : "")
                readonly property string brief: instead.split(":")[0]       // why there is no reading stands in the middle, here is no room for it
                readonly property bool old: !!d.old; readonly property color ink: old || d.wait ? Tokens.soft : Tokens.ink; readonly property color gold: old ? Tokens.faint : Tokens.gold
                readonly property bool figure: first && !d.instead && /^(Stat|Time|Timer|Hours|Progress|Trend)$/.test(d.part)
                readonly property string value: instead || ([d.figure, d.unit].filter(Boolean).join(" ") + (d.of && !first ? " of " + d.of : "")) || d.words || String(d.value ?? "")
                // What has rows shows them as rows; as the first part as many as there is room for
                readonly property var rows: instead || r.small && figure ? null : d.part === "Table" ? d.rows.map(q => { const n = d.columns.findIndex(c => c.right), w = d.columns.findIndex(c => !c.right); return [q.cells[Math.max(0, w)], w >= 0 && n >= 0 ? q.cells[n] : ""] }) : d.part === "Chart" && ((d.shape ?? "bars") === "bars" || !d.rows.length) ? d.rows.map(q => [q.name, q.words]) : d.part === "List" ? d.rows.filter(q => !q.done).map(q => [q.words, ""]) : d.part === "Hours" && first ? [["Today", d.today], ["This week", d.week]].slice(d.running ? 0 : 1) : null
                readonly property int shows: !rows ? 0 : Math.min(rows.length, Math.max(1, Math.floor((r.height - 36 - y - (first ? 14 + (label ? 38 : 0) + (figure ? 135 : 0) : label ? 42 : 0)) / 42))); readonly property int beyond: rows ? rows.length - shows : 0
                readonly property var line: d.part === "Trend" && !instead ? r.card.trace(name, d).points : d.part === "Chart" && !rows && !instead ? chart() : null
                function chart() { const v = d.rows.map(q => q.value), at = r.card.span(v).at; return v.map((q, i) => [(i + 0.5) / v.length, at(q)]) }
                readonly property string label: [d.label || (d.part === "Hours" && first ? d.running ? "Now" : "Today" : ""), old ? d.ago : ""].filter(Boolean).join(", ")

                component Say: Text { textFormat: Text.PlainText; elide: Text.ElideRight; color: Tokens.soft; font { family: Tokens.face; pixelSize: 24 } }
                Column {
                    id: box
                    width: parent.width; bottomPadding: s.first ? 14 : 0
                    // the first part
                    Say { visible: s.first && text !== ""; width: parent.width; bottomPadding: s.rows && !s.figure ? 8 : 0; text: s.label }
                    Figure { visible: s.figure; width: parent.width; size: 104; text: s.d.wait ? "–" : s.d.figure ?? ""; unit: s.d.unit ?? ""; color: s.ink; soft: s.old ? Tokens.faint : Tokens.soft }
                    Say { visible: s.first && !s.figure && s.rows === null && s.line === null && s.d.part !== "Lines" && s.d.part !== "Picture"; width: parent.width; topPadding: 6; bottomPadding: 10; text: s.value; wrapMode: Text.Wrap; maximumLineCount: 3; color: s.instead ? Tokens.soft : s.d.part === "State" && !s.d.on ? Tokens.rose : s.ink; font { pixelSize: s.instead ? 30 : s.d.part === "State" ? 60 : 40; letterSpacing: -0.6 } }
                    Rectangle { visible: s.first && s.d.share !== undefined && !s.instead; width: parent.width; height: 9; radius: 4.5; color: Tokens.edge; Rectangle { width: parent.width * Math.max(0, Math.min(1, s.d.share ?? 0)); height: 9; radius: 4.5; color: s.gold } }
                    Say { visible: s.first && s.d.part === "Timer" && text !== ""; width: parent.width; topPadding: 16; text: s.d.words ?? "" }
                    // all others
                    Item {
                        visible: !s.first && s.rows === null && !/^(Text|Lines|Picture|)$/.test(s.d.part); width: parent.width; height: s.line ? 58 : 42
                        Say { anchors { left: parent.left; right: s.line ? graph.left : said.left; rightMargin: 20; verticalCenter: parent.verticalCenter } text: s.label || s.brief }
                        Say { id: said; visible: s.line === null; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, parent.width * 0.62); text: !s.instead ? s.value : s.label ? s.brief : ""; color: s.instead ? Tokens.soft : s.d.part === "State" && !s.d.on ? Tokens.rose : s.ink; font { family: /^[$\d–-]/.test(text) ? Tokens.mono : Tokens.face; pixelSize: /^[$\d–-]/.test(text) ? 22 : 24 } }
                        Graph { id: graph; visible: s.line !== null && !s.first; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: s.old ? 130 : 236; height: 44; weight: 2.6; end: s.d.part === "Trend"; color: s.gold; points: visible ? s.line : [] }
                    }
                    Graph { visible: s.first && s.line !== null; width: parent.width; height: s.figure ? 90 : 190; weight: 2.8; end: s.d.part === "Trend"; color: s.gold; points: visible ? s.line : [] }
                    Say { visible: !s.first && s.d.part === "Text"; width: parent.width; topPadding: 6; bottomPadding: 6; wrapMode: Text.Wrap; maximumLineCount: 3; text: s.value; color: s.ink }
                    Item { visible: s.figure && s.rows !== null; width: 1; height: 14 }
                    Say { visible: !s.first && s.rows !== null && s.label !== "" && !s.instead; width: parent.width; height: 42; verticalAlignment: Text.AlignVCenter; text: s.label }
                    Repeater {
                        model: s.shows
                        Item {
                            required property int index; readonly property var q: s.rows[index] ?? ["", ""]
                            width: box.width; height: 42
                            Say { anchors { left: parent.left; right: n.left; rightMargin: 20; verticalCenter: parent.verticalCenter } text: parent.q[0]; color: s.figure ? Tokens.soft : s.ink }
                            Say { id: n; anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: parent.q[1]; color: s.ink; font { family: Tokens.mono; pixelSize: 22 } }
                        }
                    }
                    Say { visible: s.rows !== null && !s.rows.length; height: 42; verticalAlignment: Text.AlignVCenter; text: s.d.part === "List" && s.d.rows.length ? "All done" : "Nothing there" }
                    Text { visible: s.d.part === "Lines"; width: parent.width; text: s.instead || H.tail(s.d.words, s.first ? 11 : 4); textFormat: Text.PlainText; elide: Text.ElideRight; color: s.instead ? Tokens.soft : s.ink; lineHeight: 1.3; font { family: Tokens.mono; pixelSize: 20 } }
                    Image { visible: s.d.part === "Picture" && !s.instead; width: parent.width; height: visible ? s.first ? 330 : 170 : 0; asynchronous: true; cache: false; autoTransform: true; fillMode: Image.PreserveAspectFit; horizontalAlignment: Image.AlignLeft; source: visible && s.d.file ? r.card.url(s.d.file) : ""; sourceSize: Qt.size(666, 500) }
                }
            }
        }
    }
    // A table that is cut says how many rows there are more, else it is parts
    Text { visible: !r.small && n > 0; readonly property int n: { let k = 0; for (const i of col.children) { if (i.fits && i.beyond > 0) return i.beyond; if (i.fits === false) k++ } return k } anchors.bottom: parent.bottom; text: n + " more"; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 20 } }
}
