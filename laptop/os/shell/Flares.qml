import QtQuick
import Quickshell
import Quickshell.Wayland
import "hits.js" as H

// The Flares from afar: what each is called stands below it, and F2 or a double click gives it another name. A name is the engine's own for that workspace and is kept nowhere else
Scope {
    id: f
    required property Line line
    readonly property bool afar: Niri.field?.distance === 1
    readonly property var shown: [].concat(...screens.instances.map(s => s.flares.map(x => x.name)))

    property int naming: 0; property string typed: ""      // the Flare that is getting a name, and what was typed
    readonly property string name: H.short(typed); readonly property string taken: naming ? Niri.taken(name, naming) : ""      // by which other Flare
    Binding { target: f.line; property: "naming"; value: !f.naming ? "" : f.taken ? `Another Flare is called "${f.taken}"` : "Enter keeps the name, Esc does not" }
    function nameNow(id) { return H.flat(Niri.workspaces.find(w => w.id === id)?.name) }
    function begin(id) { if (naming === id) return; end(true); typed = nameNow(id); naming = id }
    // Who goes away without a word has typed the name to keep it. One that is taken can not be kept
    function end(keep) { const id = naming, good = keep && !taken && name !== nameNow(id); naming = 0; if (id && good) Niri.rename(id, name) }
    onAfarChanged: if (!afar) end(true)
    Connections { target: f.line; function onOpenChanged() { if (f.line.open) f.end(true) } }      // two can not have the keyboard

    // Mapped only from afar. The keyboard stays with the engine, which has the keys for this distance, until a name is typed
    Variants {
        id: screens
        model: Quickshell.screens
        PanelWindow {
            id: win
            required property ShellScreen modelData
            readonly property var flares: !f.afar ? [] : Niri.field.flares.map(x => ({ at: x, home: Niri.workspaces.find(w => w.id === x.workspace) })).filter(x => !x.at.deleted && x.home?.output === modelData.name)
                .map(({ at, home }) => ({ id: home.id, name: Niri.flareOf(home.id) || "New Flare", rect: at.rect, here: home.is_focused }))
            readonly property var named: flares.find(x => x.id === f.naming) ?? null
            screen: modelData; visible: flares.length > 0; color: "transparent"; exclusionMode: ExclusionMode.Ignore
            anchors { top: true; bottom: true; left: true; right: true }
            WlrLayershell.namespace: "astrid-flares"; WlrLayershell.layer: WlrLayer.Top; WlrLayershell.keyboardFocus: named ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            // Only the names take presses, everything else is the engine's
            mask: Region { regions: spots.instances }
            Variants { id: spots; model: win.flares.map(x => Qt.rect(x.rect.x, x.rect.y + x.rect.height + 6, x.rect.width, 32)); Region { required property rect modelData; x: modelData.x; y: modelData.y; width: modelData.width; height: modelData.height } }

            // Below the gold line around the present one. By number, so that a name stays the same item between the two clicks
            Repeater {
                model: win.flares.length
                Item {
                    required property int index; readonly property var flare: win.flares[index] ?? null
                    visible: flare !== null && !Niri.field?.moving && flare !== win.named; x: flare?.rect.x ?? 0; y: (flare?.rect.y ?? 0) + (flare?.rect.height ?? 0) + 6; width: flare?.rect.width ?? 0; height: 32
                    Rectangle { anchors.centerIn: parent; width: called.contentWidth + 20; height: 24; radius: 8; color: Tokens.ground; opacity: .85 }        // the wallpaper may be behind it
                    Text { id: called; anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter } horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; textFormat: Text.PlainText; text: parent.flare?.name ?? ""; color: parent.flare?.here ? Tokens.ink : Tokens.soft; font { family: Tokens.face; pixelSize: 14 } }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Niri.act("FocusWorkspace", { reference: { Id: parent.flare.id } }); onDoubleClicked: f.begin(parent.flare.id) }
                    Accessible.role: Accessible.Button; Accessible.name: "Flare " + (flare?.name ?? ""); Accessible.onPressAction: f.begin(flare.id)
                }
            }
            Rectangle {
                visible: win.named !== null; readonly property rect at: win.named?.rect ?? Qt.rect(0, 0, 0, 0)
                width: Math.min(at.width, Math.max(200, input.contentWidth + 32)); height: 26; x: at.x + (at.width - width) / 2; y: at.y + at.height + 9; radius: 9; color: Tokens.chip; border { width: 1; color: f.taken ? Tokens.rose : Tokens.gold }
                // The marked name stays marked when the keyboard goes away for a moment, so that the first letter still replaces it
                TextInput {
                    id: input
                    anchors { fill: parent; leftMargin: 14; rightMargin: 14 } clip: true; selectByMouse: true; persistentSelection: true; maximumLength: 60; horizontalAlignment: TextInput.AlignHCenter; verticalAlignment: TextInput.AlignVCenter
                    color: Tokens.ink; selectionColor: Tokens.gold; selectedTextColor: Tokens.on; font { family: Tokens.face; pixelSize: 14 }
                    cursorDelegate: Rectangle { width: 1; color: Tokens.ink; visible: input.activeFocus && input.text }
                    onVisibleChanged: if (visible) { text = f.typed; selectAll(); forceActiveFocus() }
                    onTextEdited: { const line = text.replace(/\s/g, " "), at = cursorPosition; if (line !== text) { text = line; cursorPosition = at } f.typed = text }      // three lines from the clipboard
                    Keys.onPressed: e => { const enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter; if (!enter && e.key !== Qt.Key_Escape) return; e.accepted = true; if (!e.isAutoRepeat && !(enter && f.taken)) f.end(enter) }
                    Accessible.role: Accessible.EditableText; Accessible.name: "Name of this Flare"
                    Text { visible: !input.text; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; textFormat: Text.PlainText; text: win.named?.name ?? ""; color: Tokens.faint; font: input.font }
                }
            }
        }
    }
}
