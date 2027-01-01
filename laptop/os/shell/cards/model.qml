import QtQuick
import ".."

Card {
    id: c
    title: "Astrid's model"
    property string page                      // "" providers key server models
    property var who: null; property var models: []; property string filter; property string trouble; property bool asking: false; property bool sure: false
    property var catalog: []
    readonly property var list: Core.providers.concat(catalog.filter(k => !Core.providers.some(p => p.id === k.id))).filter(p => p.kind !== "anthropic_foundry" || p.usable).sort((a, b) => !!b.active - !!a.active || !!b.usable - !!a.usable || a.name.localeCompare(b.name))   // Azure needs more than a key
    readonly property var fits: models.filter(m => filter.toLowerCase().split(/\s+/).every(w => m.toLowerCase().includes(w)))
    readonly property var modes: [["auto", "Asks before what is hard to undo or sends something out"], ["ask", "Asks before every command"], ["plan", "Only looks, changes nothing"], ["yolo", "Never asks"]]
    Component.onCompleted: { Core.read(); core("GetProviderCatalog", [], r => c.catalog = r ?? []) }
    property var here: ({ is: true }); Component.onDestruction: here.is = false
    function core(method, args, then) { const h = here; Core.call(method, args, (r, e) => { if (h.is) then(r, e) }) }   // an answer may come after the card has gone
    function open(to) { page = to; trouble = ""; asking = false; filter = word.text = ""; first() }     // a key typed for one provider must not go to another
    deep: page !== ""; onUp: open("")

    function choose(p) { who = p; if (p.usable) fetch(); else open("key") }
    function fetch() {
        const p = who; trouble = ""; asking = true
        core("FetchModels", [p.id], (r, e) => {
            if (who !== p) return
            asking = false
            if (e || !r?.ok) { page = local(p) ? "server" : "key"; trouble = /\b40[13]\b|key/i.test(r?.error ?? "") ? p.name + " did not accept this key" : Core.offline ? "Not connected. Choose a Wi-Fi network first" : p.name + " can not be reached"; first() }
            else if (!r.models.length) { page = local(p) ? "server" : "key"; trouble = p.name + " has no models yet" }
            else { models = r.models; open("models") }
        })
    }
    function local(p) { return p.id === "server" || p.id === "local" }
    // A provider of the list may not be in her settings yet: then it is added first
    function add(p, then) { if (Core.providers.some(k => k.id === p.id && k.baseUrl === p.baseUrl)) return then(); core("AddProvider", [p.id, p.name, p.kind, p.baseUrl, "", "", "", "", ""], (r, e) => { if (e || r) { asking = false; trouble = "This address can not be used" } else then() }) }
    function key(field) {
        const word = field.text.trim(); field.text = ""       // it leaves this file here and is kept nowhere in the shell
        if (!word || asking) return
        asking = true; trouble = ""
        add(who, () => core("SetProviderKey", [who.id, word], (ok, e) => { if (ok) fetch(); else { asking = false; trouble = "The key could not be saved" } }))
    }
    function server(field) {
        let url = field.text.trim(); if (!url || asking) return
        if (!/^https?:\/\//i.test(url)) url = "http://" + url
        if (!/^https?:\/\/[^\/]+\/./i.test(url)) url = url.replace(/\/*$/, "/v1")
        asking = true; trouble = ""; who = { id: "server", name: "Your server", kind: "openai_compat", baseUrl: url }
        add(who, () => core("SetProviderKey", ["server", "none"], fetch))     // the core uses a server that is not on this computer only when it has some key
    }
    function use(model) { core("SetActivity", ["lead", who.id, model], (ok, e) => { if (ok) { Core.read(); open("") } else trouble = "This could not be saved" }) }
    Timer { id: think; interval: 700 }     // a double click is not a second press
    function act(mode) { if (mode === "yolo" && !sure) { sure = true; think.restart(); return } if (mode === "yolo" && think.running) return; sure = false; core("SetMode", [mode], () => Core.read()) }

    Card.Say { visible: !Core.up; text: "Astrid is not running. This card works when she is" }
    Column {
        width: parent.width; visible: Core.up && !c.page
        Card.Say { visible: Core.known && !Core.ready; text: "Astrid thinks with a model. Choose who runs it; what you ask her is sent there"; color: Tokens.ink }
        Card.Press { text: "Provider"; note: Core.provider?.name ?? "Choose one"; onPressed: c.open("providers") }
        Card.Press { visible: !!Core.provider; text: "Model"; note: c.asking ? "Asking for the list" : Core.model || "Choose one"; onPressed: c.choose(Core.provider) }
        Card.Say { visible: !!c.trouble; text: c.trouble; color: Tokens.rose; Accessible.role: Accessible.AlertMessage }
        Card.Say { topPadding: 14; text: "What she may do" }
        Repeater { model: c.modes; Card.Press { required property var modelData; readonly property bool mine: Core.mode === modelData[0]; text: modelData[1]; noteColor: note === "In use" ? Tokens.ink : Tokens.gold; note: mine ? "In use" : modelData[0] === "yolo" && c.sure ? "Press again. She also deletes unasked" : ""; onPressed: if (!mine) c.act(modelData[0]) } }
        Card.Say { topPadding: 14; text: Core.offline ? "Not connected. Without a network Astrid can not answer, unless the model runs on this computer" : "Without a network only a model on this computer answers" }
    }
    Column {
        width: parent.width; visible: Core.up && c.page === "providers"
        Repeater { model: c.page === "providers" ? c.list : []; Card.Press { required property var modelData; text: modelData.name; note: modelData.active ? "In use" : modelData.id === "local" ? "On this computer" : modelData.usable ? "Has a key" : "Needs a key"; onPressed: c.choose(modelData) } }
        Card.Press { text: "A server of your own"; note: "By address"; onPressed: c.open("server") }
        Card.Say { visible: c.asking; text: "Asking for the list of models" }
        Card.Say { visible: !!c.trouble; text: c.trouble; color: Tokens.rose }
    }
    Column {
        width: parent.width; visible: Core.up && c.page === "key"; spacing: 8
        Card.Say { text: "The key for " + (c.who?.name ?? "") + ". You make one in your account there. It is stored on this computer only" }
        Row { spacing: 10
            Entry { id: word; width: c.width - ok.width - 10; secret: true; hint: "Paste or type the key"; onDone: c.key(word) }
            Hex { id: ok; text: "Use it"; enabled: !c.asking; onPressed: c.key(word) } }
        Card.Say { visible: c.asking || c.trouble; text: c.asking ? "Asking " + c.who?.name : c.trouble; color: c.asking ? Tokens.soft : Tokens.rose; Accessible.role: Accessible.AlertMessage }
        Card.Press { visible: !!c.who?.hasKey; text: "Remove the saved key"; onPressed: core("SetProviderKey", [c.who.id, ""], () => c.open("providers")) }
    }
    Column {
        width: parent.width; visible: Core.up && c.page === "server"; spacing: 8
        Card.Say { text: "Ollama, llama.cpp, vLLM or another server with the OpenAI interface, on this computer or in your network" }
        Row { spacing: 10
            Entry { id: address; width: c.width - go2.width - 10; hint: "Address, for example localhost:11434"; onDone: c.server(address) }
            Hex { id: go2; text: "Use it"; enabled: !c.asking; onPressed: c.server(address) } }
        Card.Say { visible: c.asking || c.trouble; text: c.asking ? "Asking the server" : c.trouble; color: c.asking ? Tokens.soft : Tokens.rose; Accessible.role: Accessible.AlertMessage }
    }
    Column {
        width: parent.width; visible: Core.up && c.page === "models"
        Entry { width: c.width; hint: "Find a model of " + (c.who?.name ?? ""); text: c.filter; onTextChanged: c.filter = text; onDone: if (c.fits.length) c.use(c.fits[0]) }
        Item { width: 1; height: 8 }
        Repeater { model: c.page === "models" ? c.fits.slice(0, 8) : []; Card.Press { required property string modelData; text: modelData; note: modelData === Core.model && c.who?.id === Core.provider?.id ? "In use" : ""; onPressed: c.use(modelData) } }
        Card.Say { visible: c.fits.length > 8 || !c.fits.length; text: c.fits.length ? c.fits.length - 8 + " more. Type a part of the name" : "No model has this name" }
        Card.Say { visible: !!c.trouble; text: c.trouble; color: Tokens.rose }
        Card.Press { visible: !!c.who && !c.local(c.who); text: "Change the key"; onPressed: c.open("key") }
    }
}
