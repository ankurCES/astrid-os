import QtQuick

// The Neural Band while it is in use: how it is claimed, what it steers, how to change that, and what each gesture does.
Column {
    id: strip; property bool guide: true; readonly property var s: band.status; readonly property bool fresh: s.state === "none" || s.state === "claiming"; spacing: 8 * root.u; visible: !root.panel
    Row { anchors.horizontalCenter: parent.horizontalCenter; spacing: 8 * root.u
        Label { anchors.verticalCenter: parent.verticalCenter; rightPadding: 8 * root.u; color: root.mist; font.pixelSize: Math.round(14 * root.u); style: Text.Outline; styleColor: "black"; text: strip.s.text !== "" ? strip.s.text : (strip.s.tv ? "The band is the TV's remote" : "Neural Band") + (strip.s.battery >= 0 ? ", " + strip.s.battery + "% charged" : "") }
        Hex { k: 1.2; visible: strip.s.state === "on"; text: "Gestures"; lit: strip.guide; onPressed: strip.guide = !strip.guide }
        Hex { k: 1.2; visible: strip.fresh; lit: strip.s.state === "none"; text: strip.s.state === "none" ? "Claim my band" : "Stop"; onPressed: band.claim(strip.s.state === "none") }
        Hex { k: 1.2; visible: !strip.fresh; text: strip.s.tv ? "Steer the deck" : "Steer the TV"; onPressed: band.aim(strip.s.tv ? "deck" : "tv") }
        Hex { k: 1.2; text: "Band off"; onPressed: band.use(false) } }
    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; visible: strip.guide && strip.s.state === "on"; width: list.width + 40 * root.u; height: list.height + 30 * root.u; color: "#f00c0d10"; Corners { anchors.fill: parent; arm: 9 }
        MouseArea { anchors.fill: parent; onClicked: strip.guide = false }
        Column { id: list; x: 20 * root.u; y: 15 * root.u; spacing: 7 * root.u
            Repeater { model: strip.s.gestures; Row { required property var modelData; spacing: 18 * root.u; Label { width: 240 * root.u; text: modelData[0]; color: root.fog; font.pixelSize: Math.round(14 * root.u) } Label { width: 350 * root.u; text: modelData[1]; color: root.paper; font.pixelSize: Math.round(14 * root.u) } } } } }
    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; visible: strip.fresh; width: steps.width + 40 * root.u; height: steps.height + 30 * root.u; color: "#f00c0d10"; Corners { anchors.fill: parent; arm: 9 }
        Column { id: steps; x: 20 * root.u; y: 15 * root.u; spacing: 9 * root.u
            Label { width: 560 * root.u; wrapMode: Text.WordWrap; color: root.signal; font.pixelSize: Math.round(14 * root.u); text: "A band has one owner. Once it is claimed here, your glasses and the Meta AI app no longer have it, until you reset it and set it up there again." }
            Repeater { model: strip.s.setup; Row { required property string modelData; required property int index; spacing: 12 * root.u; Label { width: 16 * root.u; text: index + 1; color: root.fog; font.pixelSize: Math.round(14 * root.u) } Label { width: 532 * root.u; wrapMode: Text.WordWrap; text: modelData; color: root.paper; font.pixelSize: Math.round(14 * root.u) } } } } }
}
