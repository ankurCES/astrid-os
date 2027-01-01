import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Io
import Quickshell.Services.UPower

// The face of the lock and of the sign-in. Nothing here comes from outside this folder: one import that fails, and nothing locks
Rectangle {
    id: d
    property bool signIn: false                        // asks for the name too, and can restart
    property alias name: who.text
    property string said; property bool busy: false    // busy: the password is being checked
    property string used                               // "Microphone on", while something listens or watches
    property string sees; property bool face: false    // what the infrared camera says; whether it knows somebody here
    property string waits                              // what hangs on this password, in no color: nothing is wrong
    property var art: null; property bool awake: true; property bool safe: true  // art: what hangs behind the windows, as `wallpaper draw` says it. awake: somebody may be looking. safe: what comes from another folder may come now
    signal entered(string name, string password); signal typing(); signal looked(); signal power(string what)
    property date now: new Date(); property var caps   // caps: nobody knows until the first letter
    readonly property var cell: UPower.displayDevice
    // a timer in Qt may be 5% late, 3 s in a minute: so a long wait stops short of the full minute, and a short one does the rest
    function tick() { now = new Date(); const left = 60000 - now % 60000; beat.interval = left > 4000 ? left - 3200 : left; beat.restart() }
    function take() { awake = true; rest.restart(); if (!signIn || name) pass.forceActiveFocus(); else who.forceActiveFocus() }
    color: c.ground; Component.onCompleted: { tick(); take() }
    Timer { id: beat; onTriggered: d.tick() }

    // The colors of shell/Tokens.qml, as far as they are needed here. theme: the file with the word for it, "light", "light glass", or anything else
    property string theme; readonly property string look: Quickshell.env("ASTRID_THEME") || word.text().trim(); readonly property bool light: /^light( glass)?$/.test(look); readonly property bool glass: / glass$/.test(look)
    FileView { id: word; path: d.theme; watchChanges: true; blockLoading: true; printErrors: false; onFileChanged: reload() }
    readonly property var full: light ? { ground: "#e6e9ef", line: "#ffffff", raise: "#eceff5", edge: "#d0d5df", ink: "#171a21", soft: "#545c6c", faint: "#7c8495", on: "#ffffff", gold: "#8a6109", rose: "#c02f5a" }
        : { ground: "#0b0c10", line: "#171a21", raise: "#20242e", edge: "#2b303c", ink: "#e7e9ef", soft: "#9ba2b3", faint: "#6b7282", on: "#0b0c10", gold: "#e2bd6c", rose: "#f27c9c" }
    readonly property var c: glass ? Object.assign({}, full, light ? { line: "#c7ffffff", edge: "#4d1c2438", soft: "#454d5d" } : { line: "#c72f333b", edge: "#40ffffff", soft: "#c4c9d4" }) : full

    component Say: Text { textFormat: Text.PlainText; color: d.c.soft; font { family: "Schibsted Grotesk"; pixelSize: 15 } }
    component Field: TextInput {
        id: f
        property string hint
        width: 320; height: 44; leftPadding: 16; rightPadding: 16; verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true; activeFocusOnTab: true
        color: d.c.ink; selectionColor: d.c.gold; selectedTextColor: d.c.on; font { family: "Schibsted Grotesk"; pixelSize: 17; letterSpacing: echoMode === TextInput.Password ? 5 : 0 }
        cursorDelegate: Rectangle { width: 1; color: d.c.ink; visible: f.activeFocus && f.text }    // stands still, so that the panel can rest
        Accessible.name: hint
        Rectangle { z: -1; anchors.fill: parent; radius: 14; color: d.c.line; border { width: f.activeFocus ? 2 : 1; color: f.activeFocus ? d.c.gold : d.c.edge } }
        Say { visible: !f.text; x: 16; anchors.verticalCenter: parent.verticalCenter; text: f.hint; font.pixelSize: 17 }
    }
    component Press: Rectangle {
        id: h
        property string text; signal pressed()
        implicitWidth: said.implicitWidth + 32; implicitHeight: 33; radius: 10; color: d.c.line; activeFocusOnTab: true
        border { width: activeFocus ? 2 : 1; color: activeFocus ? d.c.gold : area.containsMouse ? d.c.faint : d.c.edge }
        Keys.onReturnPressed: pressed(); Keys.onEnterPressed: pressed(); Keys.onSpacePressed: pressed()
        Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
        Say { id: said; anchors.centerIn: parent; text: h.text; color: d.c.ink; font.pixelSize: 14 }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: h.pressed() }
    }

    // The light of the glass, and the thing in front of it. Both are loaded only when everything else stands, from a path and not as an import, and where it does not work there is the plain ground. It moves for two minutes after the last touch
    Loader { anchors.fill: parent; asynchronous: true; source: d.glass && d.safe ? "file://" + Quickshell.shellPath("../wallpaper/Glow.qml") : ""; onLoaded: { item.thing = Qt.binding(() => d.art); item.day = Qt.binding(() => d.light) } }
    Loader { id: behind; anchors.fill: parent; asynchronous: true; opacity: .5; onLoaded: { item.thing = Qt.binding(() => d.art); item.day = Qt.binding(() => d.light); item.there = 0 } }
    onArtChanged: if (art) behind.source = "file://" + Quickshell.shellPath("../wallpaper/Living.qml"); else behind.source = ""
    Timer { interval: 83; repeat: true; running: d.awake && !!behind.item; onTriggered: { behind.item.t += .083; if (behind.item.there < 1) behind.item.there = Math.min(1, behind.item.there + .04) } }
    Timer { id: rest; interval: 120000; onTriggered: d.awake = false }

    MouseArea { anchors.fill: parent; onPressed: d.take() }

    Say { id: time; anchors.horizontalCenter: parent.horizontalCenter; y: d.height * .07; text: d.now.toLocaleTimeString(Qt.locale("en_US"), "h:mm AP").slice(0, -3); color: d.c.ink; font { pixelSize: d.height * .105; features: ({ "case": 1 }) } renderTypeQuality: Text.VeryHighRenderTypeQuality }        // so large, the curves have corners without it
    Say { id: day; anchors { horizontalCenter: parent.horizontalCenter; top: time.bottom } text: d.now.toLocaleDateString(Qt.locale("en_US"), "dddd, MMMM d"); color: d.art ? d.c.ink : d.c.soft; font.pixelSize: 19 }

    // The diamond in the middle. Pressed, or with Enter, it looks for the person. At the sign-in it shows who there is. Loaded from its file: should it not work, the password stands here without it
    property string way: "rest"; property var live: null; property var people: []; property bool bare: false; property bool still: false        // way, live: as in Head.qml. bare: without the diamond. still: nothing floats
    property bool opened: false; readonly property bool asks: !signIn || opened || bare || stage.status === Loader.Error        // the password stands on the lock all the time, whatever the camera does
    function press() { if (way !== "rest" || busy) return; if (!signIn) looked(); else { opened = true; take() } }
    Loader {
        id: stage
        readonly property real big: Math.min(d.height * .52, 600); property real up: d.signIn && d.asks ? 1 : 0; Behavior on up { NumberAnimation { duration: 260; easing.type: Easing.InOutQuad } }
        active: d.safe && !d.bare; asynchronous: true; source: "Head.qml"; width: big * 1.25; height: big; anchors.horizontalCenter: parent.horizontalCenter; y: d.height * ((d.signIn ? .54 : .50) - .16 * up) - height / 2
        onLoaded: { item.way = Qt.binding(() => d.way); item.live = Qt.binding(() => d.live); item.day = Qt.binding(() => d.light); item.gold = Qt.binding(() => d.c.gold); item.still = Qt.binding(() => d.still || !d.awake); item.busy = Qt.binding(() => d.busy); item.gem = Qt.binding(() => d.height * (.060 - .022 * stage.up) * (touch.containsMouse ? 1.06 : 1)) }
    }
    MouseArea { id: touch; z: d.asks ? 0 : 1; anchors.centerIn: stage; width: d.height * .16; height: width; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: stage.status === Loader.Ready && d.way === "rest"; onClicked: { d.take(); d.press() } Accessible.role: Accessible.Button; Accessible.name: d.face && !d.signIn ? "Look for me" : "Sign in"; Accessible.onPressAction: d.press() }

    component Person: Item {
        id: p
        property string name; property string full; readonly property bool chosen: !other.on && d.name === name; signal taken()
        width: 104; height: 92; activeFocusOnTab: d.asks; Keys.onReturnPressed: taken(); Keys.onEnterPressed: taken(); Keys.onSpacePressed: taken(); Keys.onRightPressed: nextItemInFocusChain(true).forceActiveFocus(); Keys.onLeftPressed: nextItemInFocusChain(false).forceActiveFocus()
        Accessible.role: Accessible.RadioButton; Accessible.name: full; Accessible.checked: chosen; Accessible.onPressAction: taken()
        Rectangle { id: tile; anchors.horizontalCenter: parent.horizontalCenter; y: 8; width: 38; height: 38; rotation: 45; radius: 5; color: p.chosen ? d.c.gold : d.c.line; border { width: p.activeFocus ? 2 : 1; color: p.activeFocus ? d.c.ink : p.chosen ? d.c.gold : over.containsMouse ? d.c.faint : d.c.edge } }
        Say { anchors.centerIn: tile; text: p.full.slice(0, 1).toUpperCase(); color: p.chosen ? d.c.on : d.c.ink; font { pixelSize: 18; weight: 600 } }
        Say { width: parent.width; y: 64; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; text: p.full; color: p.chosen ? d.c.ink : d.c.soft; font.pixelSize: 14 }
        MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: p.taken() }
    }
    Column {
        id: form; anchors.horizontalCenter: parent.horizontalCenter; y: d.height * (d.signIn ? .48 : .80); spacing: 14; opacity: d.asks ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 200 } }
        // ponytail: six people have room. Whoever is not among them types the name
        Row { visible: d.signIn && d.people.length; enabled: d.asks; anchors.horizontalCenter: parent.horizontalCenter
            Repeater { model: d.signIn ? d.people.slice(0, 6) : []; Person { required property var modelData; name: modelData.name; full: modelData.full; onTaken: { other.on = false; who.text = name; d.typing(); pass.forceActiveFocus() } } }
            Person { id: other; property bool on: false; full: "Someone else"; onTaken: { on = true; who.text = ""; d.typing(); who.forceActiveFocus() } Rectangle { visible: other.on; anchors.horizontalCenter: parent.horizontalCenter; y: 88; width: 24; height: 2; color: d.c.gold } }
        }
        Field { id: who; anchors.horizontalCenter: parent.horizontalCenter; visible: d.signIn && (other.on || !d.people.length); hint: "Name"; maximumLength: 64; onAccepted: pass.forceActiveFocus(); onTextEdited: d.typing() }
        Field {
            id: pass        // at the sign-in it has the keys also while it cannot be seen: whoever begins to type a password sees it then
            anchors.horizontalCenter: parent.horizontalCenter; hint: d.busy ? "Checking" : d.face ? "Password, or Enter to look" : "Password"; Accessible.passwordEdit: true; echoMode: TextInput.Password; passwordCharacter: "◆"; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText; maximumLength: 500
            onAccepted: if (!d.asks && !text) d.press(); else if (d.signIn && !d.name.trim()) who.forceActiveFocus(); else if (text && !d.busy) { const p = text; clear(); d.entered(d.name.trim(), p) } else if (!d.signIn) d.looked()
            onTextEdited: { d.opened = d.awake = true; rest.restart(); d.typing() }
            // Qt does not tell about Caps Lock. A letter does: big without Shift, or small with it
            Keys.onPressed: e => {
                if (e.key === Qt.Key_CapsLock && d.caps !== undefined) d.caps = !d.caps
                else if (e.key === Qt.Key_Escape) { if (text) clear(); else d.opened = false }
                else if (e.text.length === 1 && e.text.toLowerCase() !== e.text.toUpperCase()) d.caps = (e.text === e.text.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
            }
        }
    }
    Say {
        readonly property string news: [d.said, d.sees, d.waits, d.caps && d.asks ? "Caps Lock is on" : ""].filter(s => s).join(". ")
        anchors.horizontalCenter: parent.horizontalCenter; y: d.asks ? form.y + form.height + 12 : d.height * .655; width: 420; height: 44; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
        text: news || (d.asks ? "" : "Press Enter to sign in")
        color: d.said ? d.c.rose : d.art && news ? d.c.ink : d.c.soft; Accessible.role: Accessible.AlertMessage; Accessible.name: text
    }

    // As Astrid's island on the desktop: after signing in it stands in the same place
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter; y: 10; width: island.width + 30; height: 36; radius: 18; color: d.c.line; border { width: 1; color: d.c.edge }
        Row {
            id: island; x: 15; height: parent.height; spacing: 13
            Shape {
                anchors.verticalCenter: parent.verticalCenter; width: 44; height: 20; preferredRendererType: Shape.CurveRenderer
                ShapePath { strokeColor: d.c.ink; strokeWidth: 2.6; fillColor: "transparent"; PathAngleArc { centerX: 11; centerY: 10; radiusX: 7.5; radiusY: 7.5; sweepAngle: 360 } }
                ShapePath { strokeColor: d.used && !/^(Nobody gets in$|Left open for )/.test(d.used) ? d.c.gold : d.c.faint; strokeWidth: 2.6; fillColor: "transparent"; joinStyle: ShapePath.MiterJoin; PathSvg { path: "M27 2.8h11l4.2 7.2-4.2 7.2H27L22.8 10z" } }
                ShapePath { strokeWidth: -1; fillColor: d.c.gold; PathSvg { path: "M20 5.5 24.5 10 20 14.5 15.5 10z" } }
            }
            Say { visible: d.used !== ""; width: Math.min(implicitWidth, d.width - 160); height: parent.height; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: d.used; color: d.c.ink; font { family: "JetBrains Mono"; pixelSize: 13 } }
        }
    }
    Say { anchors { left: parent.left; leftMargin: 28; bottom: parent.bottom; bottomMargin: 31 } visible: d.cell.ready && d.cell.isLaptopBattery && d.cell.percentage < 0.15; text: "Battery " + Math.round(d.cell.percentage * 100) + "%" + (UPower.onBattery ? "" : ", charging"); font { family: "JetBrains Mono"; pixelSize: 13 } }
    Row {
        visible: d.signIn; spacing: 10; anchors { right: parent.right; rightMargin: 28; bottom: parent.bottom; bottomMargin: 23.5 }
        Press { text: "Restart"; onPressed: d.power("reboot") }
        Press { text: "Shut down"; onPressed: d.power("poweroff") }
    }
}
