import QtQuick

// Ask in plain words; everything that was collected answers.
FocusScope {
    id: page; readonly property var r: mind.result; readonly property bool any: (r.n || 0) > 0
    Component.onCompleted: ask.forceActiveFocus()
    TextInput {
        id: ask; width: parent.width - (say.visible ? say.width + 20 * root.u : 0); color: root.paper; font.family: root.face; font.pixelSize: 34 * root.u; selectByMouse: true; clip: true; focus: true; text: mind.asked; onTextEdited: wait.restart(); Accessible.name: "Search"
        Timer { id: wait; interval: 140; onTriggered: mind.look(ask.text) } Keys.onReturnPressed: { wait.stop(); mind.look(text) } Keys.onDownPressed: list.forceActiveFocus()
        Text { visible: !ask.text; text: "Search everything you collected"; color: root.edge; font: ask.font }
    }
    Hex { id: say; visible: !!ask.text && !root.projecting && !small; anchors.right: parent.right; y: 6 * root.u; text: "Ask MiniMax"; onPressed: mind.question(ask.text) }
    Rectangle { y: 50 * root.u; width: parent.width; height: 1; color: ask.activeFocus ? root.fog : root.edge }

    Column { // before anything was asked: what can be asked
        visible: !ask.text && !page.any; y: 84 * root.u; spacing: 12 * root.u
        Label { text: mind.ready ? "For example" : "Reading everything in"; font.pixelSize: 15 * root.u }
        Repeater { model: mind.ready ? ["open networks near home", "loudest streets after 1 pm", "bluetooth speakers", "strongest towers", "cars at the driveway yesterday evening"] : []
            Text { required property string modelData; text: modelData; color: tip.containsMouse ? root.paper : root.mist; font.family: root.face; font.pixelSize: 21 * root.u; MouseArea { id: tip; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: mind.look(parent.text) } } }
    }

    Item { // how it was understood, in how many ways it can be narrowed, and when it all was
        id: head; visible: !!ask.text || page.any; y: 66 * root.u; width: parent.width; height: 172 * root.u
        Row { id: chips; spacing: 18 * root.u; Repeater { model: page.r.chips || []; Label { required property string modelData; text: modelData; color: root.signal; font.pixelSize: 14 * root.u } } }
        Text { y: 26 * root.u; textFormat: Text.PlainText; width: parent.width; text: page.r.text || ""; color: root.paper; font.family: root.face; font.pixelSize: 19 * root.u; elide: Text.ElideRight }
        Item { y: 66 * root.u; width: parent.width; height: 60 * root.u; visible: page.any
            Repeater { model: page.r.when || []; Item { required property var modelData; x: modelData.f * parent.width; width: parent.width / 96 - 2; height: parent.height; Column { anchors.bottom: parent.bottom; width: parent.width; Repeater { model: modelData.parts; Rectangle { required property var modelData; width: parent.width; height: Math.max(modelData.h * 60 * root.u, 1.5); color: modelData.tint } } } } }
            Rectangle { anchors.top: parent.bottom; anchors.topMargin: 3; width: parent.width; height: 1; color: root.edge } }
        Row { y: 140 * root.u; spacing: 22 * root.u; visible: page.any
            Repeater { model: page.r.kinds || []; Item { required property var modelData; readonly property bool on: mind.kind === "" || mind.kind === modelData.key; width: one.width; height: one.height; opacity: on ? 1 : 0.45; activeFocusOnTab: true; Accessible.role: Accessible.Button; Accessible.name: modelData.name; Keys.onReturnPressed: mind.sift(modelData.key)
                Row { id: one; spacing: 7 * root.u; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7 * root.u; height: width; rotation: 45; color: modelData.tint; antialiasing: true } Label { text: modelData.name; color: hov.containsMouse ? root.paper : root.mist } Label { text: modelData.n.toLocaleString(Qt.locale("en_US"), "f", 0) } }
                MouseArea { id: hov; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: mind.sift(modelData.key) } } } }
    }

    ListView {
        id: list; visible: page.any; y: head.y + head.height + 14 * root.u; width: parent.width * 0.58; height: parent.height - y; clip: true; model: page.r.rows || []; boundsBehavior: Flickable.StopAtBounds; keyNavigationEnabled: true; currentIndex: 0; onCurrentIndexChanged: if (activeFocus && model[currentIndex]) mind.pick(model[currentIndex].j)
        delegate: Item { id: hit; required property var modelData; required property int index; width: list.width; height: 50 * root.u; readonly property bool on: mind.chosen.j === modelData.j
            Rectangle { anchors.fill: parent; color: hit.on ? "#16181d" : over.containsMouse ? "#0e1013" : "transparent" } Rectangle { width: 2; height: parent.height; color: root.signal; visible: hit.on }
            Rectangle { x: 16 * root.u; anchors.verticalCenter: parent.verticalCenter; width: 8 * root.u; height: width; rotation: 45; color: hit.modelData.tint; antialiasing: true }
            Label { x: 38 * root.u; y: 7 * root.u; width: parent.width - 200 * root.u; text: hit.modelData.name; color: root.paper; font.pixelSize: 15 * root.u; elide: Text.ElideRight } Label { x: 38 * root.u; y: 27 * root.u; width: parent.width - 200 * root.u; text: hit.modelData.detail; elide: Text.ElideRight }
            Label { anchors { right: parent.right; rightMargin: 14 * root.u; verticalCenter: parent.verticalCenter } text: hit.modelData.when } MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; onClicked: { list.currentIndex = hit.index; mind.pick(hit.modelData.j) } } } }
    Rectangle { // the answer in sentences, and exactly what left this Mac for it
        id: talk; readonly property var t: mind.talk; property bool open: false; visible: t.open === true; onVisibleChanged: open = false; anchors.fill: parent; anchors.topMargin: 56 * root.u; color: "black"; z: 3; MouseArea { anchors.fill: parent }
        Flickable { anchors.fill: parent; anchors.topMargin: 22 * root.u; contentHeight: said.height + 40; clip: true; boundsBehavior: Flickable.StopAtBounds
            Column { id: said; width: Math.min(parent.width, 860 * root.u); spacing: 16 * root.u
                Text { visible: talk.t.able; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; lineHeight: 1.3; text: talk.t.busy ? "MiniMax is reading what the search found" : talk.t.trouble || talk.t.answer || ""; color: talk.t.busy ? root.fog : talk.t.trouble ? "#ff9c8a" : root.paper; font.family: root.face; font.pixelSize: 20 * root.u }
                Column { visible: !talk.t.able; spacing: 12 * root.u; width: parent.width
                    Text { text: "Add your MiniMax key"; color: root.paper; font.family: root.face; font.pixelSize: 24 * root.u } Label { width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25; font.pixelSize: 14 * root.u; text: "Only needed for answers in full sentences. The key stays in a file on this Mac that only you can read. For each question MiniMax gets the question and up to 30 of the rows found, without coordinates, hardware addresses or full number plates." }
                    Entry { id: token; hint: "API key"; secret: true; width: 460 * root.u; onDone: put.pressed() } Hex { id: put; text: "Save key"; onPressed: { mind.key(token.text); token.text = "" } } }
                Row { spacing: 8 * root.u; Hex { text: "Back to the results"; onPressed: mind.hush() } Hex { visible: (talk.t.sent || []).length > 0; text: talk.open ? "Hide what was sent" : "Show what was sent"; onPressed: talk.open = !talk.open } Hex { visible: talk.t.able && !talk.t.busy; text: "Remove key"; onPressed: mind.key("") } }
                Repeater { model: talk.open ? talk.t.sent : []; Text { required property string modelData; width: said.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: modelData; color: root.mist; font.family: "JetBrains Mono"; font.pixelSize: 12 * root.u } } } }
    }
    Facts { visible: page.any && it.name !== undefined; anchors { left: list.right; leftMargin: 30 * root.u; right: parent.right } y: list.y }
}
