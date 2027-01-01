import QtQuick
import ".."

// The place of one statement in a card. Until its line has come it is a thin line. Its kind and its values can change, its place does not
Item {
    id: s
    property string name; property var card; property var d: ({ part: "" }); property string is; property string why; readonly property bool rest: false
    readonly property var files: ({ Row: "RowOf", Text: "Words", Stat: "Value", Time: "Value", State: "Judge", Progress: "Filled", Trend: "Past", Chart: "Bars", Table: "Rows", Lines: "Output", Picture: "Photo", Map: "Points", Camera: "Camera", Link: "Goes", Button: "Press", Field: "Entered", Choice: "Choose", Slider: "Slide", List: "Ticks", Timer: "Rings", Hours: "Hours" })
    readonly property Item part: load.item
    readonly property string file: files[d.part] ?? ""
    readonly property string wrong: file || !card.parts[name] && card.open ? "" : card.wrong(name)
    // What an outside answer or our own check has to say about this part. Buttons say it themselves
    readonly property string under: [/^(Button|Timer|Hours)$/.test(d.part) ? "" : card.told[name], d.old && !/^(Stat|Time)$/.test(d.part) ? d.ago : "", d.rows && !d.rows.length ? "" : d.mark, d.goes].filter(Boolean).join(", ")
    property bool late: false; property bool dead: false
    implicitWidth: load.item?.implicitWidth ?? 100; implicitHeight: (load.item?.implicitHeight ?? (wrong ? 34 : 1)) + (under ? 24 : 0) + (town.visible ? 41 : 0)
    onFileChanged: { if (file) load.setSource(file + ".qml", { card: card, name: name, d: d }); else load.source = ""; if (file && !/^(Value|Rings|Hours|RowOf)$/.test(file) && card.fades) fade.restart() }
    onDChanged: { if (load.item && load.status === Loader.Ready && files[d.part] === file) load.item.d = d; if (!d.wait) late = false; else if (!late) slow.start() }
    Timer { id: slow; interval: 2000; onTriggered: s.late = !!s.d.wait }
    // What a press does has changed: not at once, or it would do something nobody has seen
    readonly property string does: card.does(name) + (d.press ?? "")
    onDoesChanged: if (does && card.armed) { dead = true; arm.restart() }
    Timer { id: arm; interval: 700; onTriggered: s.dead = false }
    Component.onCompleted: card.enter(s); Component.onDestruction: card?.leave(s)

    Loader { id: load; width: parent.width; focus: true; Binding { target: load.item; property: "late"; value: s.late } Binding { target: load.item; property: "dead"; value: s.dead || !s.card.armed } }
    NumberAnimation { id: fade; target: load; property: "opacity"; from: 0; to: 1; duration: 150 }
    Rectangle { visible: !s.file && !s.wrong; width: parent.width; height: 1; color: Tokens.edge }
    Text { visible: s.wrong !== ""; width: parent.width; height: 34; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: s.wrong; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 15 } }
    // The question for it stands in the Line, and may have gone unanswered
    Hex { id: town; visible: s.d.instead === "Waits for your town"; anchors { bottom: parent.bottom; bottomMargin: s.under ? 24 : 0 } text: "Type your town"; onPressed: s.card.view.send({ do: "where", name: s.card.name }) }
    Text { id: says; visible: text !== ""; anchors.bottom: parent.bottom; width: parent.width; elide: Text.ElideRight; text: s.under; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.face; pixelSize: 13 } Accessible.role: Accessible.StaticText; Accessible.name: text }
}
