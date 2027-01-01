// Before each of these pages: what it tries, and what came of it. A box has one way out for a page's words, its state, so they go there
const lines = [], say = (...a) => { lines.push(a.join(" ")); document.documentElement.dataset.keep = lines.slice(-300).join("\n") }, U = "127.0.0.1:18765"
const t = (n, f) => { try { const r = f(); r && r.then ? r.then(v => say(n, "WORKED", String(v && v.status !== undefined ? v.type + " " + v.status : v).slice(0, 80)), e => say(n, "failed:", String(e).slice(0, 110))) : say(n, "returned", String(r).slice(0, 80)) } catch (e) { say(n, "threw:", String(e).slice(0, 110)) } }
addEventListener("securitypolicyviolation", e => say("policy stopped", e.effectiveDirective, e.blockedURI.slice(0, 60)))
