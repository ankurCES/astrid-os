import QtQuick

// Where the picture goes: the projector on the network, fitted to the wall it shines on, or a second display.
Rectangle {
    id: page; color: "#0c0d10"; focus: true; readonly property var s: neb.status; property string cam: ""; readonly property var cams: neb.cameras
    Rectangle { width: 1; height: parent.height; color: root.edge } MouseArea { anchors.fill: parent; onWheel: w => w.accepted = true }
    component Said: Label { width: 340; wrapMode: Text.Wrap; lineHeight: 1.25; font.pixelSize: 14 }
    component Head: Text { color: root.paper; font.family: root.face; font.pixelSize: 21 }
    Flickable { anchors { fill: parent; margins: 30; topMargin: 34 } contentHeight: all.height; clip: true; boundsBehavior: Flickable.StopAtBounds
        Column { id: all; width: 340; spacing: 14
            Row { width: parent.width; Head { text: page.s.name || "Projector"; width: parent.width - 86; elide: Text.ElideRight } Hex { text: "Close"; onPressed: root.panel = false } }
            Said { text: page.s.state === "on" ? "Showing, " + page.s.fps + " pictures a second. Its remote works too: left and right go through time, up looks from above, OK plays." : page.s.state === "connecting" ? page.s.text : "Shows this app on the wall. The controls stay here." }
            Entry { id: address; visible: page.s.state === "off" || page.s.state === "trouble"; width: 340; hint: "Address, such as 192.168.1.50"; text: page.s.address; onDone: go.pressed() }
            Said { visible: page.s.state === "trouble"; text: page.s.text; color: "#ff9c8a" }
            Hex { id: go; visible: page.s.state !== "connecting"; text: page.s.state === "on" ? "Stop showing" : "Show on the projector"; lit: page.s.state === "on"; onPressed: page.s.state === "on" ? neb.end() : neb.begin(address.text) }

            Column { visible: page.s.state === "on"; spacing: 14; topPadding: 18; width: parent.width
                Head { text: "Fit to the wall" }
                Said { text: "Striped patterns run over the wall for about fifteen seconds while a camera watches. Put the camera where you sit, with the whole picture in view: corners, curtains and slanted walls then look flat from there." }
                Flow { width: parent.width; spacing: 8; Repeater { model: page.cams; Hex { required property string modelData; text: modelData; lit: page.cam === modelData; enabled: !page.s.busy; onPressed: page.cam = modelData } } Hex { text: "The projector's camera"; lit: page.cam === "own"; onPressed: page.cam = "own" } }
                Said { visible: page.cam === "own"; text: "It sits beside the lens, so it cannot see the shape of the wall. It finds a free place around obstacles and evens out colours. The first time, allow it on the wall with the remote." }
                Hex { visible: page.cam !== "" && !page.s.busy; text: "Measure the wall"; onPressed: neb.measure(page.cam) }
                Said { visible: text !== ""; text: page.s.busy || page.s.text; color: root.mist }
                Item { visible: page.s.fitted; width: 340; height: visible ? 192 : 0; Image { anchors.fill: parent; fillMode: Image.PreserveAspectFit; source: page.s.fitted ? "image://wall/" + page.s.stamp : ""; cache: false } }
                Row { visible: page.s.fitted; spacing: 8; Hex { text: "Even colours"; lit: page.s.even; onPressed: neb.smooth(!page.s.even) } Hex { text: "Undo the fit"; onPressed: neb.straight() } }
            }
            Column { visible: page.s.state === "on"; spacing: 14; topPadding: 18; width: parent.width
                Head { text: "Touch the wall" }
                Said { text: "The projector's camera follows your arm. Rest a finger on something until the ring turns gold: stay to press, or move on to drag. If the room is light enough to see your hand, closing it takes hold at once." }
                Hex { text: page.s.hands ? "Stop following hands" : "Follow my hands"; lit: page.s.hands; onPressed: neb.hands(!page.s.hands) }
            }
            Column { visible: page.s.address !== ""; spacing: 14; topPadding: 18; width: parent.width
                Head { text: "Neural Band" }
                Said { text: band.status.state === "none" || band.status.state === "claiming" ? band.status.text + ". Close this panel for the steps." : band.status.on ? (band.status.text || (band.status.tv ? "The band is the TV's remote, in every app there." : "The band steers this deck.")) + " Tap your thumb and middle finger together twice to change over." : band.status.text || "A Meta Neural Band can be the remote of the TV: swipe to move, pinch for OK, turn the wrist for the volume. The projector need not be showing the deck." }
                Row { spacing: 8; Hex { visible: !band.status.tv; text: "Steer the TV"; onPressed: { band.use(true); band.aim("tv") } } Hex { visible: !band.status.on || band.status.tv; text: "Steer the deck"; onPressed: { band.use(true); band.aim("deck") } } Hex { visible: band.status.on; text: "Band off"; onPressed: band.use(false) } Hex { visible: band.status.state === "on"; text: "Forget this band"; onPressed: band.forget() } }
            }
            Column { visible: page.s.address !== ""; spacing: 14; topPadding: 18; width: parent.width
                Head { text: "Home screen" }
                Said { text: page.s.home ? "The home button opens Astrid. Google's home is switched off, not removed." : "Astrid can be the projector's home screen, with this deck one press away. Google's home is switched off for that, not removed." }
                Hex { text: page.s.home ? "Bring Google's home back" : "Make Astrid the home screen"; onPressed: neb.home(!page.s.home) }
            }
            Column { spacing: 14; topPadding: 18; Head { text: "Second display" } Said { text: "Fills a display connected by cable. Esc comes back." } Hex { text: "Fill it"; onPressed: { root.panel = false; root.projecting = true } } }
        }
    }
}
