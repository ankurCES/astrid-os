import QtQuick
import QtQuick.Effects

// Something that came: a press does what it offers, the cross or a push to the side puts it away. `flat`: a row of the open island
Item {
    id: n
    property var card: null; property bool flat: false; signal done()
    implicitHeight: words.height + (flat ? 18 : 26); Accessible.role: Accessible.AlertMessage; Accessible.name: card?.text ?? ""; Accessible.onPressAction: does()
    function does() { const c = card; if (!c?.act) return; if (!flat) away(); c.act(); done() }
    function away() { if (flat) card?.shut(); else parent.shut(card) }
    Item {
        id: body
        width: n.width; height: n.height; opacity: 1 - Math.min(1, Math.abs(x) / 220)
        Behavior on x { enabled: !drag.active; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        DragHandler { id: drag; yAxis.enabled: false; onActiveChanged: if (!active) { if (Math.abs(body.x) > 90) n.away(); else body.x = 0 } }
        RectangularShadow { visible: !n.flat; anchors.fill: ground; radius: 18; blur: 30; offset.y: 8; color: Tokens.shadow }
        Rectangle { id: ground; anchors.fill: parent; radius: n.flat ? Tokens.row : 18; color: n.flat ? area.containsMouse || n.activeFocus ? Tokens.raise : "transparent" : Tokens.line; border { width: n.flat ? 0 : 1; color: n.card?.calls ? Tokens.gold : Tokens.edge } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: n.card?.act ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: n.does() }
        Column {
            id: words
            x: n.flat ? 10 : 18; y: n.flat ? 9 : 13; width: n.width - x - 46; spacing: 3
            Text { width: parent.width; text: n.card?.text ?? ""; textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: n.flat ? 2 : 4; elide: Text.ElideRight; color: Tokens.ink; font { family: Tokens.face; pixelSize: n.flat ? 14 : 15 } }
            Text { visible: text !== ""; width: parent.width; text: n.card?.act ? n.card.note ?? "" : ""; textFormat: Text.PlainText; elide: Text.ElideRight; color: n.card?.calls ? Tokens.gold : Tokens.soft; font { family: Tokens.mono; pixelSize: 12 } }
            Row { visible: (n.card?.more?.length ?? 0) > 0; topPadding: 6; spacing: 8; Repeater { model: n.card?.more ?? []; Hex { required property var modelData; text: modelData[0]; onPressed: { const act = modelData[1]; n.away(); act() } } } }
        }
        Press { anchors { right: parent.right; rightMargin: n.flat ? 0 : 7; top: parent.top; topMargin: n.flat ? 2 : 7 } name: "close"; what: "Put away"; tone: Tokens.faint; activeFocusOnTab: n.flat; onPressed: n.away() }
    }
}
