import QtQuick
import QtMultimedia

// Your cameras, what is in the picture right now, and everything they have seen.
FocusScope {
    id: page; readonly property var cams: eyes.cameras; property bool adding: false; property var open: null; readonly property bool blinkOn: eyes.status.step === "in"

    Text { id: note; textFormat: Text.PlainText; visible: eyes.status.trouble !== ""; text: eyes.status.trouble; color: "#ff9c8a"; font.family: root.face; font.pixelSize: 14 * root.u; anchors.bottom: parent.bottom }

    Column { // connecting
        visible: !page.cams.length || page.adding; width: 460 * root.u; spacing: 14 * root.u; z: 2
        Text { text: "Connect Blink"; color: root.paper; font.family: root.face; font.pixelSize: 28 * root.u }
        Label { width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25; font.pixelSize: 14 * root.u; text: !eyes.status.able ? "The part that talks to Blink is not installed on this Mac yet." : page.blinkOn ? "Your Blink cameras are connected." : "Sign in with your Blink account. The password is used once and not kept." }
        Column { visible: eyes.status.able && !page.blinkOn && eyes.status.step !== "code"; spacing: 10 * root.u; Entry { id: user; hint: "Email" } Entry { id: word; hint: "Password"; secret: true; onDone: sign.pressed() } Item { width: 1; height: 4 } Hex { id: sign; text: "Sign in"; onPressed: { eyes.signIn(user.text, word.text); word.text = "" } } }
        Column { visible: eyes.status.step === "code"; spacing: 10 * root.u; Entry { id: pin; hint: "Code from Blink"; onDone: eyes.code(text) } Row { spacing: 8 * root.u; Hex { text: "Continue"; onPressed: eyes.code(pin.text) } Hex { text: "Start over"; onPressed: eyes.signOut() } } }
        Hex { visible: page.blinkOn; text: "Sign out of Blink"; onPressed: eyes.signOut() }
        Label { visible: text !== ""; text: eyes.status.text; color: root.mist }
        Item { width: 1; height: 18 * root.u }
        Text { text: "Add another camera"; color: root.paper; font.family: root.face; font.pixelSize: 21 * root.u }
        Label { width: parent.width; wrapMode: Text.Wrap; text: "The address of a camera on your network, or a video file."; font.pixelSize: 14 * root.u }
        Entry { id: name; hint: "Name" } Entry { id: address; hint: "rtsp://, http:// or a file"; width: 460 * root.u; onDone: put.pressed() }
        Row { spacing: 8 * root.u; Hex { id: put; text: "Add"; onPressed: if (address.text) { eyes.add(name.text, address.text); name.text = address.text = ""; page.adding = false } } Hex { visible: page.cams.length > 0; text: "Back"; onPressed: page.adding = false } }
    }

    GridView { // the wall
        id: wall; visible: page.cams.length > 0 && !page.adding; width: parent.width * 0.68; height: parent.height - 50 * root.u; clip: true; boundsBehavior: Flickable.StopAtBounds; readonly property int across: page.cams.length === 1 ? 1 : page.cams.length < 5 ? 2 : 3; cellWidth: width / across; cellHeight: (cellWidth - 14 * root.u) * 9 / 16 + 54 * root.u; model: page.cams
        delegate: Item { id: cam; required property var modelData; readonly property var s: eyes.now[modelData.name] || ({ boxes: [], state: "" }); width: wall.cellWidth; height: wall.cellHeight
            Item { id: frame; width: parent.width - 14 * root.u; height: width * 9 / 16
                Rectangle { anchors.fill: parent; color: "#08090b" } Image { anchors.fill: parent; source: cam.s.still || ""; fillMode: Image.PreserveAspectFit; opacity: 0.75; visible: !cam.s.playing; cache: false }
                VideoOutput { id: video; anchors.fill: parent; visible: cam.s.playing === true; fillMode: VideoOutput.PreserveAspectFit; Component.onCompleted: eyes.onto(cam.modelData.name, videoSink); Component.onDestruction: eyes.onto(cam.modelData.name, null) }
                Repeater { model: cam.s.boxes || []; Corners { required property var modelData; readonly property rect r: video.contentRect; x: r.x + modelData.x * r.width; y: r.y + modelData.y * r.height; width: modelData.w * r.width; height: modelData.h * r.height; tint: modelData.parked ? root.fog : root.paper; arm: Math.min(14, width / 3); thick: 1.6
                    Rectangle { visible: !modelData.parked; y: -height - 3; width: said.implicitWidth + 12; height: said.implicitHeight + 6; color: "#e0000000"; Label { id: said; anchors.centerIn: parent; text: modelData.text; color: root.paper } } } }
                Corners { anchors.fill: parent } }
            Label { y: frame.height + 10 * root.u; text: cam.modelData.name; color: root.paper; font.pixelSize: 15 * root.u } Label { y: frame.height + 29 * root.u; text: cam.s.state || (cam.modelData.blink ? "Watches for movement" : ""); width: parent.width - 220 * root.u; elide: Text.ElideRight }
            Row { visible: !root.projecting; y: frame.height + 8 * root.u; anchors { right: frame.right } spacing: 8; Hex { visible: !cam.modelData.blink; text: "Remove"; onPressed: eyes.remove(cam.modelData.name) } Hex { text: cam.s.live ? "Stop" : "Watch live"; lit: cam.s.live === true; onPressed: eyes.watch(cam.modelData.name) } } } }
    Row { visible: wall.visible && !root.projecting; anchors.bottom: parent.bottom; spacing: 14 * root.u; Hex { text: "Add a camera"; onPressed: page.adding = true } Label { anchors.verticalCenter: parent.verticalCenter; text: page.blinkOn ? "Live view uses the camera's battery. Movement is looked at by itself." : ""; } }

    ListView { // what was seen
        id: list; visible: wall.visible; anchors { left: wall.right; leftMargin: 20 * root.u; right: parent.right; top: parent.top; bottom: parent.bottom } clip: true; model: eyes.list; spacing: 4 * root.u; boundsBehavior: Flickable.StopAtBounds
        delegate: Item { id: ev; required property var modelData; width: list.width; height: 74 * root.u; Rectangle { anchors.fill: parent; color: over.containsMouse ? "#16181d" : "transparent" }
            Image { x: 6 * root.u; anchors.verticalCenter: parent.verticalCenter; width: 104 * root.u; height: 60 * root.u; source: ev.modelData.picture; sourceSize.width: 220; fillMode: Image.PreserveAspectCrop; asynchronous: true; cache: false } Label { x: 122 * root.u; y: 13 * root.u; width: parent.width - 126 * root.u; text: ev.modelData.title; color: root.paper; font.pixelSize: 15 * root.u; elide: Text.ElideRight } Label { x: 122 * root.u; y: 36 * root.u; width: parent.width - 126 * root.u; text: ev.modelData.when + ", " + ev.modelData.camera; elide: Text.ElideRight }
            MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.open = ev.modelData } } }
    Label { visible: wall.visible && !list.count; anchors { left: list.left; right: list.right; top: list.top } wrapMode: Text.Wrap; font.pixelSize: 15 * root.u; lineHeight: 1.25; text: "Nothing seen yet. People, vehicles, animals and packages appear here, with the number plate when it can be read." }

    Rectangle { // one of them, large
        id: big; visible: page.open !== null; anchors.fill: parent; color: "#f4000000"; z: 3; MouseArea { anchors.fill: parent; onClicked: page.open = null }
        Column { anchors.centerIn: parent; spacing: 12 * root.u; Image { id: shot; source: page.open ? page.open.picture : ""; width: Math.min(page.width * 0.72, 1280); height: width * 9 / 16; fillMode: Image.PreserveAspectFit; cache: false; Corners { anchors.fill: parent } }
            Text { textFormat: Text.PlainText; text: page.open ? page.open.title : ""; color: root.paper; font.family: root.face; font.pixelSize: 26 * root.u } Label { text: page.open ? page.open.when + ", " + page.open.camera : ""; font.pixelSize: 14 * root.u }
            Row { spacing: 12 * root.u; Entry { id: who; visible: page.open !== null && page.open.plate !== ""; hint: "Whose car is this?"; text: page.open ? page.open.known : ""; onDone: keep.pressed() } Hex { id: keep; visible: who.visible; text: "Save name"; onPressed: { eyes.call(page.open.plate, who.text); page.open = null } } Hex { text: "Delete"; onPressed: { eyes.forget(page.open.id); page.open = null } } } } }
}
