import QtQuick
import Quickshell.Io
import ".."

// Whose face the lock did not know, and when. The faces come from root's helper after Super+Y, and are nowhere else once this card is closed
Card {
    id: c
    title: "Who tried to unlock"
    property var all: []; property string said
    Process {
        id: ask; stdout: SplitParser { onRead: line => { try { const t = JSON.parse(line); if (/^data:image\/png;base64,[\w+\/=]+$/.test(t.pic)) c.all = c.all.concat(t) } catch (e) { c.said = line } } }
        onStarted: { c.all = []; c.said = "" } onExited: code => { if (!code && command[2]) c.all = [] }
    }
    Card.Say { text: !Facts.tries ? Facts.knowsFace ? "Nobody was turned away yet" : "The lock looks at faces once yours may open it" : Facts.tries.all === 1 ? "One face was not known" : Facts.tries.all + " faces were not known. You may be among them, turned away or in bad light" }
    Card.Press { visible: !!Facts.tries && !c.all.length; text: "Show the faces"; note: "Needs Super+Y"; onPressed: if (!ask.running) ask.exec(["/usr/bin/os-sys", "tries"]) }
    Flow {
        width: parent?.width ?? 0; spacing: 14; visible: c.all.length > 0
        Repeater {
            model: c.all
            Item {
                id: one; required property var modelData; width: 128; height: 184; activeFocusOnTab: true; readonly property string when: Qt.formatDate(new Date(modelData.at * 1000), "ddd, MMM d") + "\n" + new Date(modelData.at * 1000).toLocaleTimeString(Qt.locale("en_US"), "h:mm:ss AP")
                Accessible.role: Accessible.Graphic; Accessible.name: "A face, " + when.replace("\n", ", ")
                Rectangle { width: 128; height: 144; radius: 12; color: "#0b0c10"; border { width: one.activeFocus ? 2 : 1; color: one.activeFocus ? Tokens.gold : Tokens.edge } Image { anchors { fill: parent; margins: 4 } source: one.modelData.pic; fillMode: Image.PreserveAspectFit; smooth: true; cache: false } }
                Text { y: 148; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: one.when; textFormat: Text.PlainText; color: Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } }
            }
        }
    }
    Card.Press { visible: !!Facts.tries; text: "Empty this log"; note: "Needs Super+Y and your password"; onPressed: if (!ask.running) ask.exec(["/usr/bin/os-sys", "tries", "empty"]) }
    Card.Say { visible: text !== ""; text: c.all.length ? "" : c.said }
}
