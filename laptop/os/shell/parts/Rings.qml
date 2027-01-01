import QtQuick
import ".."

// Timer. The keeper counts and rings; this shows what is left
Part {
    id: p
    implicitHeight: col.height
    Accessible.role: Accessible.StaticText; Accessible.name: [label || card.title, instead || d.figure, d.words].filter(Boolean).join(", ")
    Column {
        id: col
        width: p.width
        Part.Say { visible: text !== ""; width: parent.width; text: p.label; Accessible.ignored: true }
        Figure { width: parent.width; height: 52; text: p.instead ? "–" : p.d.figure ?? ""; unit: p.instead }
        Item { width: 1; height: 6 }
        Rectangle { width: parent.width; height: 6; radius: 3; color: Tokens.edge; Rectangle { width: parent.width * Math.max(0, Math.min(1, p.d.share ?? 0)); height: 6; radius: 3; color: Tokens.gold } }
        Item { width: 1; height: 16 }
        Row {
            spacing: 14
            Hex { text: p.d.running ? "Stop" : p.d.rang ? "Again" : p.d.share < 1 ? "Go on" : "Start"; lit: !p.d.running && p.card.next === p.name; enabled: !p.dead && !p.instead; focus: true; onPressed: p.card.order(p.name, { action: p.d.running ? "timer.stop" : "timer.start", args: { timer: p.name }, typed: { [p.name]: p.d.minutes } }) }
            Hex { visible: !p.d.running && !p.d.rang && p.d.share < 1; text: "Start over"; enabled: !p.dead; onPressed: p.card.order(p.name, { action: "timer.stop", args: { timer: p.name }, typed: {} }) }
            Part.Say { height: 33; verticalAlignment: Text.AlignVCenter; text: p.card.told[p.name] || (p.d.words ?? "") }
        }
    }
}
