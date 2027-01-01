import QtQuick
import QtWebEngine

// The window of a box: the page, and around it what the page can not reach: its name, a strip that says what it is, and the back
Window {
    id: w
    required property var prof; required property string token; required property string script; required property string name; required property bool called      // called: it was in the middle once, or was opened by name
    property string how; property string foot; property var back: null      // back: what the view says about it: rows as in a card, and the text
    signal said(string what, string value)
    // The colors of shell/Tokens.qml, which is not in here. The page gets the same ones, see head.html
    property bool light: false; onLightChanged: shine(); property bool glass: false; onGlassChanged: shine(); function shine() { v.runJavaScript(`document.documentElement?.toggleAttribute("light", ${light}), document.documentElement?.toggleAttribute("glass", ${glass})`, WebEngineScript.ApplicationWorld) }
    readonly property var c: light ? { ground: "#e6e9ef", sheet: "#fbfcfe", raise: "#eceff5", faint: "#7c8495", ink: "#171a21", soft: "#545c6c", gold: "#8a6109", rose: "#c02f5a" } : { ground: "#0b0c10", sheet: "#12141a", raise: "#20242e", faint: "#6b7282", ink: "#e7e9ef", soft: "#9ba2b3", gold: "#e2bd6c", rose: "#f27c9c" }
    component Say: Text { textFormat: Text.PlainText; color: w.c.soft; font { family: "Schibsted Grotesk"; pixelSize: 14 } Accessible.role: Accessible.StaticText; Accessible.name: text }
    component Press: Rectangle {
        id: p; property alias text: t.text; signal pressed()
        implicitWidth: t.width + 32; implicitHeight: 33; radius: 10; color: w.c.raise; border { width: activeFocus ? 2 : area.containsMouse ? 1 : 0; color: activeFocus ? w.c.gold : w.c.faint } activeFocusOnTab: true
        Keys.onPressed: e => { if (!e.isAutoRepeat && [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(e.key)) pressed(); else e.accepted = false }
        Say { id: t; anchors.centerIn: parent; color: w.c.ink }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: p.pressed() }
        Accessible.role: Accessible.Button; Accessible.name: text; Accessible.onPressAction: pressed()
    }

    // ---- its size, as a card's: 500 wide until it is called, then 760 and as high as the page, two frames later: the engine says its old size once more when it gets the keyboard, and that would win. At rest the page keeps its size and is drawn smaller, or it would lose what is painted
    title: name; color: glass ? "transparent" : c.sheet; visible: true; width: wide ? 760 : 500; height: wide ? tall : 466
    Rectangle { anchors.fill: parent; visible: w.glass; color: w.light ? "#b0f7f9fc" : "#8c2a2d34" }  // a clear color of the window itself is drawn too bright
    minimumWidth: 320; minimumHeight: 200; maximumWidth: wide ? 760 : 500; maximumHeight: wide ? tall : 466
    required property bool wide; onCalledChanged: if (called) widen.start()
    Timer { id: widen; interval: 40; onTriggered: w.wide = true }
    readonly property int most: (Screen.height || 1067) - 83; property int tall: Math.min(724, most); readonly property bool rest: width < 560
    readonly property int strip: rest ? 48 : 24; readonly property real big: rest ? Math.min((width - 56) / 704, (height - 72 - strip) / v.height) : Math.max(1, Math.min(2, width / 760, height / tall))
    // In the middle it only grows, as its place there goes by its height. Once, half a second after the page began, it takes the height that this has
    property int last: tall; function fit(h) { last = Math.min(most, Math.max(466, h + 84)); if (how !== "middle" || last > tall) tall = last }
    Timer { id: settled; interval: 500; onTriggered: w.tall = w.last }
    onHowChanged: if (how === "middle") called = true
    onRestChanged: arm.restart()
    function seen() { v.visible = false; Qt.callLater(() => { v.visible = Qt.binding(() => !w.back); if (!back) v.forceActiveFocus() }) }

    Say { x: 28; y: 22; width: (w.rest ? w.width : source.x) - 52; elide: Text.ElideRight; text: w.name; color: w.c.ink; font { pixelSize: w.rest ? 28 : 21; letterSpacing: w.rest ? -0.3 : 0 } Accessible.role: Accessible.Heading }
    Say {
        id: source; visible: !w.rest; anchors { right: parent.right; rightMargin: 28 } y: 28; text: w.back ? "Box" : "Source"; color: over.containsMouse ? w.c.gold : w.c.soft; font.pixelSize: 13; Accessible.role: Accessible.Button; Accessible.onPressAction: w.turn()
        MouseArea { id: over; anchors { fill: parent; margins: -10 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: w.turn() }
    }

    // ---- the page
    WebEngineView {
        id: v
        x: Math.max(0, (w.width - width * scale) / 2); y: w.rest ? 72 : 60; width: 760; height: w.tall - 84; scale: w.big; transformOrigin: Item.TopLeft; visible: !w.back; focus: true
        profile: w.prof; backgroundColor: w.glass ? "transparent" : w.c.sheet
        settings {
            localContentCanAccessRemoteUrls: false; localContentCanAccessFileUrls: false; allowRunningInsecureContent: false
            javascriptCanOpenWindows: false; javascriptCanAccessClipboard: false; javascriptCanPaste: false; allowWindowActivationFromJavaScript: false
            pluginsEnabled: false; pdfViewerEnabled: false; fullScreenSupportEnabled: false; screenCaptureEnabled: false; hyperlinkAuditingEnabled: false; dnsPrefetchEnabled: false
            navigateOnDropEnabled: false; errorPageEnabled: false; localStorageEnabled: false; allowGeolocationOnInsecureOrigins: false; webRTCPublicInterfacesOnly: true; focusOnNavigationEnabled: false; playbackRequiresUserGesture: true
            unknownUrlSchemePolicy: WebEngineSettings.DisallowUnknownUrlSchemes; webGLEnabled: false; touchIconsEnabled: false
        }
        userScripts.collection: [{ name: "ours", worldId: WebEngineScript.ApplicationWorld, injectionPoint: WebEngineScript.DocumentCreation, sourceCode: w.script }]
        onJavaScriptConsoleMessage: (level, m, line) => {
            if (m.startsWith(w.token)) { const i = m.indexOf(" "); w.hears(m.slice(w.token.length, i), m.slice(i + 1)) }
            else if (level === WebEngineView.ErrorMessageLevel && w.errors++ < 5) w.said("error", line + " " + m)
        }
        onNavigationRequested: r => { if (String(r.url) !== "box://piece/") r.reject() }
        onLoadingChanged: i => { if (i.status === WebEngineView.LoadStartedStatus) { w.errors = 0; settled.restart(); arm.restart() } }
        onRenderProcessTerminated: (status, code) => { late.stop(); w.dead = true; if (w.again) w.load(); else w.ill = code === 9 ? "It used too much memory" : "It stopped working" }        // 9: the kernel ended it, at the limit of the scope
        // All that a page can ask for: no
        onJavaScriptDialogRequested: r => { r.accepted = true; r.dialogReject() }
        onPermissionRequested: p => p.deny()
        onFullScreenRequested: r => r.reject()
        onRegisterProtocolHandlerRequested: r => r.reject()
        onFileDialogRequested: r => { r.accepted = true; r.dialogReject() }
        onColorDialogRequested: r => { r.accepted = true; r.dialogReject() }
        onContextMenuRequested: r => r.accepted = true
        onTooltipRequested: r => r.accepted = true
    }
    Connections { target: w.prof; function onDownloadRequested(d) { d.cancel() } }
    property int errors: 0; property bool dead: false; property bool again: false; property string ill      // why the page does not go on
    function load() { ill = ""; dead = again = newer = loose = much = sends = false; if (String(v.url)) v.reload(); else v.url = "box://piece/" }
    // One question at a time has 3 s. A page that is busy with itself for longer is said to hang
    function put(js, then) { late.start(); v.runJavaScript(js, WebEngineScript.ApplicationWorld, r => { late.stop(); if (ill === late.words) ill = ""; then?.(r) }) }
    Timer { id: late; readonly property string words: "It does not answer"; interval: 3000; onTriggered: w.ill = words }
    Timer { running: w.how === "middle" && !w.ill; interval: 2000; repeat: true; onTriggered: w.put("1") }
    function start() { if (dead) return load(); again = true; said("stuck", v.renderProcessPid) }

    // ---- what our script in the page says. A press counts only 0.7 s after the page stands where it is
    property bool newer: false; property bool sends: false; Timer { id: arm; interval: 700 }
    function hears(what, more) {
        if (what === "ready") { shine(); said("ready", "") }
        else if (what === "size") fit(+more)
        else if (what === "keep") keep()
        else if (what === "newer") newer = true
        else if (what === "loose") loose = more !== ""
        else if (what === "odd") said("odd", more)
        else if (what === "copy") v.runJavaScript("getSelection().toString() || (e => e?.value?.slice(e.selectionStart, e.selectionEnd) ?? '')(document.activeElement)", WebEngineScript.ApplicationWorld, r => { if (r) said("text", r) })
        else if (what === "do" && !arm.running && !sends && how === "middle") { sends = true; put("self.shot?.()", () => part(0, more)) }
    }
    function part(at, name) { put(`self.part?.(${at})`, r => { if (!sends) return; if (r) { said("picture", r); part(at + r.length, name) } else { sends = false; said("did", name) } }) }
    function give(o) { v.runJavaScript(`self.gives?.(${o})`, WebEngineScript.ApplicationWorld) }
    function file(n, data) { v.runJavaScript(`self.file?.(${JSON.stringify(n)}, "${data}")`, WebEngineScript.ApplicationWorld) }
    property bool much: false; property bool loose: false; readonly property bool lost: loose || much; onLostChanged: said("loose", lost ? "1" : "")       // what was done in it would go with it
    function keep(then) { put("self.state?.()", r => { much = (r ?? "").length > 65536; if (!much) said("kept", r ?? ""); then?.() }) }
    // Leaves with its state, or without it when the page does not say it
    property string leaves
    function leave() { if (dead || gone.running) return said("gone", leaves); gone.start(); keep(() => said("gone", leaves)) }
    Timer { id: gone; interval: 500; onTriggered: w.said("gone", w.leaves) }
    onClosing: c => { c.accepted = false; leaves = "yes"; leave() }

    // ---- the strip. It is always there, for a page can paint any number and any question
    Rectangle {
        anchors.bottom: parent.bottom; width: parent.width; height: w.strip; color: w.c.ground
        Say { id: is; x: 28; anchors.verticalCenter: parent.verticalCenter; text: w.rest && says.text ? "Box" : "Box. No network, no files"; font { family: "JetBrains Mono"; pixelSize: w.rest ? 22 : 12 } }
        Say {
            id: says; anchors { left: is.right; leftMargin: w.rest ? 20 : 28; right: does.left; rightMargin: does.text ? 24 : 0; verticalCenter: parent.verticalCenter } horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; color: w.c.ink; font.pixelSize: w.rest ? 24 : 13
            text: w.ill || (w.rest ? w.foot.split(". ")[0] : w.foot) || (w.much ? "This is too much to be kept" : w.loose && !w.rest ? "What you do here is not kept" : "")
        }
        Say {
            id: does; visible: text !== ""; anchors { right: parent.right; rightMargin: 28; verticalCenter: parent.verticalCenter } color: w.c.gold; font.pixelSize: 13; text: w.rest ? "" : w.ill ? "Start again" : w.newer ? "Take the newer picture" : ""; Accessible.role: Accessible.Button; Accessible.onPressAction: act()
            function act() { if (w.ill) w.start(); else { w.newer = w.loose = false; w.foot = ""; v.runJavaScript("self.take?.()", WebEngineScript.ApplicationWorld) } }
            MouseArea { anchors { fill: parent; margins: -6 } cursorShape: Qt.PointingHandCursor; onClicked: does.act() }
        }
    }

    // ---- the back, as that of a card
    function turn() { if (back) { back = null; v.forceActiveFocus() } else said("state", "back") }
    Shortcut { sequence: "F2"; onActivated: w.turn() }
    Shortcut { sequence: "Escape"; enabled: !!w.back; onActivated: w.turn() }
    onBackChanged: if (back) edit.forceActiveFocus(); else arm.restart()
    Flickable {
        visible: !!w.back; y: 60; width: parent.width; height: parent.height - y - w.strip; contentHeight: col.height + 40; clip: true; boundsBehavior: Flickable.StopAtBounds
        Keys.onPressed: e => { const d = { [Qt.Key_Up]: -60, [Qt.Key_Down]: 60, [Qt.Key_PageUp]: -height * 0.9, [Qt.Key_PageDown]: height * 0.9 }[e.key]; if (d) contentY = Math.max(0, Math.min(contentHeight - height, contentY + d)); else e.accepted = false }
        Column {
            id: col; x: 28; y: 12; width: parent.width - 56; spacing: 14
            Repeater {
                model: w.back?.rows ?? []
                Item {
                    required property var modelData; width: col.width; height: says.height
                    Say { width: 176; text: parent.modelData.of; elide: Text.ElideRight; color: w.c.ink }
                    Column { id: says; x: 200; width: parent.width - 200; spacing: 3; Say { width: parent.width; wrapMode: Text.Wrap; text: modelData.says; color: modelData.wrong ? w.c.rose : w.c.ink } Say { visible: text !== ""; width: parent.width; wrapMode: Text.Wrap; text: modelData.more; font { family: "JetBrains Mono"; pixelSize: 12 } } }
                }
            }
            Item { width: col.width; height: 33; Say { anchors.verticalCenter: parent.verticalCenter; text: "As it is written" } Press { id: edit; anchors.right: parent.right; text: "Edit"; onPressed: w.said("state", "edit") } }
            Say { width: col.width; wrapMode: Text.WrapAnywhere; text: w.back?.text ?? ""; color: w.c.ink; lineHeight: 1.3; font { family: "JetBrains Mono"; pixelSize: 13 } }
        }
    }
}
