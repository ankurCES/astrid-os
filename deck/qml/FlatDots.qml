import QtQuick
import Flat

// The points of the Explore screen on the CardputerZero (flat.py): plain coloured triangles, moved and scaled as a whole.
Item { id: all; clip: true; readonly property real k: page.v[2]
    Item { x: all.width / 2; y: all.height / 2; scale: all.k; transformOrigin: Item.TopLeft
        Item { x: -page.v[0]; y: -page.v[1]
            Item { visible: explore.streets > 0.01; opacity: explore.streets; scale: explore.ground[2]; transformOrigin: Item.TopLeft; Paint { x: -explore.ground[0]; y: -explore.ground[1]; Component.onCompleted: explore.hang(this, "roads") } }
            Paint { Component.onCompleted: explore.hang(this, "dots") } } } }
