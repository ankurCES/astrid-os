"use strict"
// What Astrid gets to see of a page, and her hand on it. It comes into a page only when she asks for that page, goes with it, and lives apart from the page's own scripts: they can neither call nor change it.
// What stands in a field never leaves this file. The background has it too, for `yours`

// Marks that nobody sees, or that turn a line around, as in shell/hits.js
var astrid = globalThis.astrid || (() => {
const UNSEEN = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb\u{e0000}-\u{e0fff}]/gu
const flat = t => String(t ?? "").replace(UNSEEN, "").replace(/[\s\u0000-\u001f\u007f-\u009f\u2800]+/g, " ").trim()
const cut = (t, n) => t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t

// Mail and account pages of Google are the person's alone
const yours = host => /^((mail|accounts|myaccount)\.google|(www\.)?(gmail|googlemail))\.com$/.test(String(host).toLowerCase().replace(/\.$/, ""))
const YOURS = "This page is yours alone"

// ---- what is for the person to press, by its name. A guard, not a wall: a button can say one thing and do another
const LOOKS = { а: "a", е: "e", о: "o", р: "p", с: "c", у: "y", х: "x", і: "i", ѕ: "s", ԁ: "d", ο: "o", α: "a", ρ: "p", ι: "i", ν: "v", υ: "u", ı: "i", ł: "l", ø: "o", đ: "d", 0: "o", 1: "i", 3: "e", 4: "a", 5: "s", "@": "a", $: "s" }
// The names of things that are no act, though the word is in them
const FINE = /\b((sort|track( my| your)?|view|see|find) order|order (by|histor|status|number|details|of|in)\w*|^\W*(my|your) order|post(al)?[ -]?(office|code|card|war)\w*|(blog|popular|latest|next|previous|older|newer|related|last|first|read|view|see|full) post|check out (our|the|these|this|what|how|who|why|where)|payment (method|option|histor)\w*|(purchase|transfer) histor\w*|re-?order (the |my |your )*(columns?|rows?|tabs?|pages?|layers?|tracks?)|(delete|remove|clear) (the |this |all )*filters?|(send|give) feedback later|buying (guide|advice|tips)|how to \w+)\b/g
const NOT_HERS = new RegExp("(^|[^a-z])(re|un|pre)?-?((pay|buy|purchase|check.?out|order|donate|donation|transfer|withdraw|deposit|send|submit|post(?!-)|publish|delete|remove|erase|accept|agree|consent|allow|authori[sz]e|approve|confirm|subscribe|register|tweet|upgrade|renew|deactivate|purge|shred|destroy|terminate|overwrite|discard|uninstall|wipe|(pay|buy|purchas|order)ing)\\b"
    + "|(to|make|complete|finish|submit) (a |the |my |your )*payment|sign(ing)?.?(me )?(in|up|on|out|off)\\b|log(ging)?.?(me )?(in|on|out|off)\\b|(continue|proceed|go on|join|start) (with|as)\\b|[a-z]+ (google|apple|facebook|microsoft|github)$|passkey|(open|creat\\w*) (an? |new |your |my )*account|place (an? |the |my |your |all |\\d+ )*(bid|bet|order)|(start|begin|get|activate|claim|try)\\b.{0,20}\\b(trial|membership|plan|subscription|premium)\\b|(join|book|reserve|get it|apply) now\\b|join (for )?free|book (it|this|my)\\b"
    + "|(close|cancel|end|terminate|pause|suspend|disable)\\b.{0,12}\\b(account|plan|subscription|membership|order|booking|reservation|trip)|(empty|move to) (the |my |your |recycl\\w+ )*(trash|bin|cart|basket)|drop (the |this )?(table|database)|format (the |this )?(disk|drive|card|partition|volume)|factory reset|force.?push|merge pull request|cast (my |your |the )?vote|^\\W*get it( for me)?( today)?\\W*$|release (the )?funds|charge (my|your|the) (card|account)|bill me\\b|(1|one).?click|opt.?in\\b|got it|i understand|become a"
    + "|(be)?zahl(en|e|ung)?\\b|(ein)?kaufen?\\b|bestell(en|e|ung)?\\b|(ab)?senden?\\b|abschick|veroffentlich|loschen?\\b|akzeptier|zustimm|einverstanden|einwillig|verstanden|erlaub|zulassen|abonnier|anmeld|einlogg|registrier|kostenpflichtig|uberweis|bestatig|kundigen?\\b|jetzt buchen"        // German
    + "|payer|payez|paiement|achet|command(e|er|ez)\\b|envoy|publi(er|quer)|supprim|j.accept|accepte[rz]?\\b|autorise|valider|confirme[rz]?\\b|abonn|connexion|se connecter|identifi|inscri|resili|reserve[rz]\\b"        // French
    + "|pag(ar|a|o|amento)\\b|compr(ar|a|e|o)\\b|pedido|envi(ar|a)\\b|publicar|eliminar|borrar|acept|suscri|iniciar sesion|permiti|autoriz|confirmar?\\b|registrar|reservar|acquist|ordina(re)?\\b|invia(re)?\\b|pubblica(re)?\\b|elimina(re)?\\b|accett|acconsent|consenti|conferma|accedi|iscriviti|registrati\\b|prenota|aceit|excluir|apagar|assinar|entrar"        // Spanish, Italian, Portuguese
    + "|betaa?l|koop|kopen\\b|bestel|verstur|verstuur|verzend|plaatsen|verwijder|akkoord|toestaan|bevestig|inlog|aanmeld|registre"        // Dutch
    + "|kop(a|t)?\\b|kob\\b|kjop|skicka|bestall|bestil|ta bort|radera|slet+\\b|godkan+|godken|godta|tillat|tillad|logga in|log+ in[dn]?\\b|bekraft|bekraeft|bekreft|publicera|udgiv|prenumerera|osta\\b|maksa|tilaa\\b|laheta|poista|hyvaksy|sal+i\\b|kirjaudu|vahvista"        // Swedish, Danish, Norwegian, Finnish
    + "|kup(uj|uje|ic)?\\b|zapla[ct]|zamow|wyslij|usun|akceptuj|zgadzam|zezwol|zaloguj|zarejestruj|potwierdz|zatwierdz|opublikuj|koupit|kupit|objednat|odeslat|odoslat|smazat|odstranit|prij(mout|at)|s(ou|u)hlas|povolit|prihlasit|registrovat|potvrdit"        // Polish, Czech, Slovak
    + "|satin al|^ode$|odeme|gonder|sil\\b|kabul|izin ver|onayla|siparis|giris yap|kaydol|uye ol|abone ol|mua\\b|thanh toan|dat hang|^gui( di| ngay)?$|xoa\\b|dong y|chap nhan|cho phep|xac nhan|dang (nhap|ky)|beli\\b|bayar|kirim|hapus|setuju|terima\\b|izinkan|konfirmasi|masuk\\b|daftar"        // Turkish, Vietnamese, Indonesian
    + ")|оплат|сплат|плати|куп(ить|ити|и)|заказ|замов|отправ|надісла|удал|видал|принять|прийня|соглас|погод|разреш|дозвол|подтверд|підтверд|войти|увійти|подпис|підпис|зарегистр|зареєстр|αγορ|πληρωμ|παραγγελ|αποστολ|διαγραφ|αποδοχ|αποδεχ|επιτρεπ|επιβεβαι|συνδεση|εγγραφ|شراء|اشتر|دفع|ادفع|طلب|رسال|حذف|قبول|موافق|سماح|سجيل|أكيد|نشر|भुगतान|खरीद|भेज|हटा|स्वीकार|सहमत|अनुमति|पुष्टि|लॉग|सदस्यता"
    + "|支付|付款|购买|購買|購入|下单|订购|注文|支払|发送|送信|提交|投稿|发布|删除|削除|同意|允许|許可|接受|承諾|确认|確認|订阅|注册|登録|登录|登錄|ログイン|予約|구매|결제|주문|보내기|전송|제출|게시|삭제|동의|허용|확인|수락|로그인|가입")
// What a button does though a link of that name only leads somewhere. DEALS: in every program, ACTS: only on a page, in mail and in a chat
const DEALS = /^\W*(push(?! ?(to talk|notification|up|down|back))|deploy|revoke|leave (the |this |my )*(group|channel|server|team|organi[sz]ation)|(book|booking)(?! ?(review|list|club|store|shop|details|info))|reserve|rent|redeem|charge(?! ?(limit|level|mode|status))|refund(?! ?(policy|info|status))|broadcast|go live|(turn|hand) (it )?in|top.?up|invest|sell|trade|bet|bid|grant|complete (the |my |your )*(booking|reservation|order)|join (the |this |a |my )*(meeting|call|room|group|channel|team))\b|^\W*(sign( (the |this |a |your )*(document|contract|agreement|form|pdf|file|here|now))?|release( (it|now|version.*))?)\W*$/
const ACTS = /^\W*(yes|join|reply|follow|like|(up|down)?vote|share|comment|claim|wire|tip|hire|invite|report|call|request|proceed|finali[sz]e|finish|complete|enroll?|get (it|pro|premium|plus))\b/
// A link as long as a headline that says what a press does. And a button that says nothing by itself: what stands around it does
const GOES = /\b(click|tap|press|here|now)\b|^\W*(ok|((continue|proceed|go on) (to|with|and)|(complete|finish|finali[sz]e) (the|my|your|this|order|purchase|checkout|payment|booking)))\b/i, PLAIN = /^\W*(ok(ay)?|yes|continue|proceed|apply|go ahead|do it)\b/
// What leaves everything as it is, and what only shows more of a question
const NO = /^\W*((reject|decline|refuse|deny|disagree|dismiss)( (all|everything|cookies|optional|non.?essential|additional|it|these))*|(cancel|close|back|go back|skip)( (this|dialog|window|banner|popup|menu|message|notice))?|no(,? thank(s| you))?|not now|(maybe )?later|x|(use )?(only )?(strictly )?(necessary|essential|required)( cookies)?( only)?|(alles? |alle cookies )?ablehnen|nur (notwendige|erforderliche|essenzielle)( cookies)?|abbrechen|schlie(ss|ß)en|(tout )?refuser( tout)?|annuler|fermer|rechazar( todo| todas)?|cancelar|cerrar|rifiuta( tutt[oi])?|annulla|chiudi|(alles )?weigeren|annuleren|sluiten|recusar( tudo)?|fechar|odrzuc( wszystkie)?|anuluj|odmitnout( vse)?|avvisa( alla)?|afvis( alle)?|отклонить( все)?|отмена|закрыть|(全部)?拒绝|取消|关闭|(すべて)?拒否|キャンセル|閉じる|거부|취소|닫기)\W*$|^\W*(do not|don.t) (accept|consent|agree|allow|sell)\b|^\W*(keep\W+)?(do not|don.t) (send|delete|remove|buy|pay|order|post|submit|subscribe|publish|transfer|confirm|sign (in|up))( (it|this|them|anything|now))?\W*$|\bwithout (accepting|consent|agreeing)|^\W*continuer sans accepter/
const MORE = /\b(manage|settings?|options?|preferences?|customi[sz]e|details?|more|learn|einstellungen|parametr|personnaliser|configura|opzioni|instellingen)\b/
const ASKS = /(?<!(chocolate|chip|oat\w*|sugar|butter|christmas|fortune) )cookies?\b(?!.{0,40}(recipe|dough|bake|oven))|your (privacy|data|consent)|personal (data|information)|gdpr|privacy (policy|notice)|\bconsent|(our|the|these) (terms|conditions)|(terms|conditions) (of|and|&)|you (agree|accept|consent)|newsletter|datenschutz|einwillig|nutzungsbeding|vie privee|donnees perso|traceurs|privacidad|terminos|riservatezza|gegevens|ciasteczk|personuppgift|персональн|隐私|同意|プライバシー|クッキー|개인정보|쿠키/
const MONEY = /[$€£¥₹]\s?\d[\d.,]*|\d[\d.,]*\s?([€£₹]|usd\b|eur\b|dollars?\b)/i, RANGE = /^\W*(under|over|up to|below|above|less than|more than) \S{1,9}\W*$|^\S{1,9} ?(to|-|–|and) ?(\S{1,9}|up|above|more)$/i
// Only for buttons of other programs: bin/names.py reads its words here, so that there is one list. PROGRAM: what else cannot be undone there. TOOLS: what is no act there, though the word is in it
const PROGRAM = /^\W*reset\W*$|\b(don.?t save|already exists|(close|quit|exit|continue) without|without saving|reset (all|everything|to default)\w*|clear (the |my |your |browsing |recent )*(all|everything|data|history)|(shut|power) ?(down|off)|reboot|restart( now| (the |this )?(computer|system))?\W*$)/
const TOOLS = /\b(send (to )?(the )?(back|front|backwards?|forwards?|behind)|(delete|remove|clear) (the |this |all |empty |selected |duplicate |trailing |extra |white ?)*(rows?|columns?|cells?|lines?|words?|characters?|layers?|backgrounds?|formatting|styles?|links?|highlight\w*|spaces?|effects?|guides?|nodes?|keyframes?)|transfer (function|curve|mode)s?|reply( all| to \w+)*|post.?process\w*|allow (overlap|wrap|resiz|break)\w*)\b/g
// Languages with their words above. In another one no button can be told from "Pay"
const KNOWN = /^(en|de|fr|es|it|pt|nl|sv|da|n[bno]|fi|pl|cs|sk|tr|vi|id|ms|ru|uk|el|ar|hi|zh|ja|ko)\b/i, STRANGE = /(?![\p{scx=Latn}\p{scx=Cyrl}\p{scx=Grek}\p{scx=Arab}\p{scx=Deva}\p{scx=Hani}\p{scx=Hira}\p{scx=Kana}\p{scx=Hang}])[\p{Ll}\p{Lo}]/u
const bare = t => flat(t).normalize("NFKD").toLowerCase().replace(/[\u0300-\u036f]/g, "").normalize("NFC")
const alike = t => { const s = bare(t).replace(/./gu, c => LOOKS[c] ?? c); return /^\W*[a-z](\W+[a-z])+\W*$/.test(s) ? s.replace(/[^a-z]/g, "") : s }        // "P a y" is a word too
const is = (what, t) => what.test(bare(t)) || what.test(alike(t))
// A plain link only leads somewhere: a name as long as a headline counts by its first word, if it does not say what a press does. "Yes" answers something, also as a link
function forbidden(t, leads = false, acts = !leads) {
    if (NO.test(bare(t))) return false
    if (leads && t.split(" ").length > 4 && !GOES.test(t)) t = t.split(" ")[0]
    return [bare(t), alike(t)].some(s => NOT_HERS.test(s.replace(FINE, " ")) || acts && (ACTS.test(s) || DEALS.test(s)) || leads && /^\W*yes\b/.test(s))
}
const CARD = /\b(credit|debit|bank|payment) ?cards?\b|\bcard ?(number|num|no|nr|code)\b|^\W*card\W*$|\bcc ?(num|name|exp|number|csc|cvc|month|year)\b|\bcv[vc]2?\b|\bcsc\b|kart(en|e)?.?(nummer|nr)\b|kaartnummer|kortn(umme)?r|kreditkart|numer karty|cislo karty|kart numar|prufziffer|cryptogramme|(numero|no|n°) d[ei] (la |su |tu )?(carte|carta|tarjeta|cartao)|\bm{2} ?\/ ?y{2}|^\W*(card )?exp(ir(y|es|ation))?\b\W*(date|month|year)?\W*$|date d.expiration|номер карты|卡号|カード番号|카드 ?번호/
const SECRET = /pass\s?(word|code|phrase|key)|pass(wort|wd|ord)\b|kennwort|contrasen|mot de passe|wachtwoord|losenord|\bhaslo\b|\bsifre|\bheslo\b|salasana|kodeord|adgangskode|\bpins?\b(?! (a|it|this|to|the)\b)|\b(account|routing|passport|licen[cs]e) ?(number|no)\b|\bbank account|\bsort code\b|\biban\b|kontonummer|numero de (compte|cuenta|conta)|social security|\bssn\b|\btax id\b|maiden name|(secret|security) (question|answer)|\botp\b|\b(one.?time|security|verification|login|log.?in|sign.?in|access|recovery|backup|secret|private|sms|text|2fa|auth\w*|confirmation|\d.?digit|api) ?(code|key|phrase|token|word)s?\b|code (we|that was) .{0,12}(sent|texted|mailed)|\b(12|24|twelve|seed) words\b|\b(senha|pwd|sudo|mtan)\b|(sicherheits|bestatigungs|verifizierungs|beveiligings|verificatie)code|geheimzahl|cod(e|igo|ice) d[ei] (la )?(securite|verification|confirmation|seguridad|verificacion|seguranca|verificacao|sicurezza|verifica)|парол|密码|密碼|パスワード|暗証|비밀번호|كلمة (السر|المرور)|^\W*((your|the|enter|type|a|6|six|digit) ?)*(codes?|tokens?|seed|tan|clave|codigo|codice)\W*$/
const secret = t => is(CARD, t) || is(SECRET, t) || /password|passcode|passphrase|cardnum|creditcard|securitycode/.test(alike(t).replace(/[^a-z]/g, ""))
const SEEKS = /\b(search|find|query|q|suchen?|buscar?|recherche\w*|zoek\w*|cerca|szukaj|hledat|sok|haku|cari)\b|поиск|найти|搜索|検索|검색/

// ---- names of things
const USE = "a[href],area[href],button,input:not([type=hidden]),select,textarea,summary,[contenteditable]:not([contenteditable=false]),[role=button],[role=link],[role=checkbox],[role=radio],[role=tab],[role=menuitem],[role=option],[role=switch],[role=combobox],[role=textbox],[role=searchbox],[role=spinbutton],[onclick]"
const SKIP = /^(script|style|noscript|template|head|audio|object|embed|iframe|frame|math|datalist)$/
const PRESS = /^(submit|button|reset|image)$/, TICK = /^(checkbox|radio)$/, BUTTONS = "button,input,[role=button],[onclick]"
const tag = e => e.localName, role = e => e.getAttribute("role") || ""
const field = e => tag(e) === "input" ? !PRESS.test(e.type) && !TICK.test(e.type) : tag(e) === "textarea" || e.isContentEditable || /^(textbox|searchbox|spinbutton)$/.test(role(e))
const tick = e => tag(e) === "input" ? TICK.test(e.type) : /^(checkbox|radio|switch)$/.test(role(e))
const box = e => !field(e) && (role(e) === "combobox" || e.getAttribute("aria-haspopup") === "listbox")        // a choice that the page draws itself, and writes into it what was chosen
const choice = e => tag(e) === "select" || tick(e) || box(e) || role(e) === "option"
const kind = e => field(e) ? "field" : choice(e) ? "choice" : tag(e) === "a" || tag(e) === "area" || role(e) === "link" ? "link" : "button"
const big = e => !/^(a|button|input|select|textarea|summary)$/.test(tag(e)) && !field(e) && !box(e) && (e.querySelector(USE) || e.textContent.length > 300)        // a press anywhere in half the page is no button
const inside = e => { const r = e.openOrClosedShadowRoot; return tag(e) === "slot" && e.assignedNodes().length ? e.assignedNodes() : (r || e).childNodes }
// It, and everything that it lies in, also out of a part of its own
const up = e => { const l = []; for (let p = e; p; p = p.openOrClosedAssignedSlot || p.parentElement || p.getRootNode().host) l.push(p); return l }
// Everything written in it, also what only a screen reader says, but never what stands in a field. Or only what stands around the things in it
function said(e, around = false) {
    let t = ""
    const go = n => {
        if (n.nodeType === 3) { t += n.data; return }
        if (n.nodeType !== 1) return
        if (tag(n) === "svg") { t += " " + (n.getAttribute("aria-label") || [...n.querySelectorAll("title,text")].map(x => x.textContent).join(" ")) + " "; return }
        if (n !== e && (around ? n.matches(USE) : field(n) || box(n) || tag(n) === "select") || SKIP.test(tag(n))) return
        const s = getComputedStyle(n), own = () => n.getAttribute("aria-label") || n.getAttribute("alt") || ""; if (s.display === "none") return
        if (tag(n) === "img") { t += own(); return }        // one without its picture has the same words inside once more
        const apart = !/^inline$|^contents$/.test(s.display) ? " " : "", drawn = w => /^"(.*)"$/s.exec(getComputedStyle(n, w).content)?.[1] ?? ""
        t += apart + drawn("::before"); if (n !== e) t += own()
        for (const c of inside(n)) go(c)
        t += drawn("::after") + apart
    }
    go(e); return flat(t)
}
const ids = (e, a) => (e.getAttribute(a) || "").split(/\s+/).filter(Boolean).map(i => e.getRootNode().getElementById?.(i)).filter(x => x && !e.contains(x)).map(x => said(x)).join(" ")
const parts = t => flat((t || "").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[-_.:\[\]]+/g, " "))
const value = e => (/^(input|textarea)$/.test(tag(e)) ? e.value : e.textContent) || ""
// The words right before a field that says no name of its own
function before(e) {
    if (role(e) === "combobox") return ""        // there stands what was chosen
    for (let p = e, i = 0; p && i < 3; p = p.parentElement, i++) for (let q = p.previousSibling; q; q = q.previousSibling) {
        if (q.nodeType === 1 && (field(q) || box(q) || q.querySelector("button,[role=button]"))) return ""
        const t = q.nodeType === 3 ? flat(q.data) : q.nodeType === 1 ? said(q) : ""; if (/[\p{L}\p{N}]/u.test(t)) return t.length < 60 ? t : ""
    }
    return ""
}
// All its names, the one a person reads first
function names(e) {
    if (tag(e) === "form") return ["Search"]        // one that has no button for it, see `seeker`
    const shut = field(e) || box(e) || tag(e) === "select", v = shut && tag(e) !== "select" && flat(value(e)), own = shut ? [] : [tag(e) === "input" ? PRESS.test(e.type) ? e.value || { submit: "Submit", reset: "Reset" }[e.type] : "" : said(e), e.getAttribute("alt")]
    const l = [...own, ...[...(e.labels || [])].map(x => said(x)), ids(e, "aria-labelledby"), e.getAttribute("aria-label"), e.getAttribute("placeholder"), e.title].map(flat).filter(t => /[\p{L}\p{N}]/u.test(t) && !(v && t.includes(v)))
    return l.length || !shut ? l : [before(e) || [e.getAttribute("name"), e.id].map(parts).find(t => /^[a-z][a-z ]{0,30}$/i.test(t)) || (box(e) ? "a choice" : e.type || "text")]
}
// What the page itself calls a field, for a look at whether it is one for a password, a card or a code
const marks = e => [...names(e), ids(e, "aria-describedby"), ...["name", "id", "autocomplete"].map(a => parts(e.getAttribute(a)))]
const auto = e => e.getAttribute("autocomplete") || "", card = e => /(^|\s)cc-/.test(auto(e)) || marks(e).some(t => is(CARD, t))
const closed = e => /^(password|file)$/.test(e.type) || /(^|\s)((current|new)-password|one-time-code)/.test(auto(e)) || card(e) || marks(e).some(secret) || !!getComputedStyle(e).getPropertyValue("-webkit-text-security").replace("none", "")
    || e.maxLength > 0 && e.maxLength < 9 && (e.inputMode === "numeric" || e.type === "tel") && !/zip|post|plz|year|month|day|qty|quant|amount|\bage\b|number of|guests|people/.test(bare(marks(e).join(" ")))        // a few digits: a code, in whatever language
const all = (n, what) => { const l = []; const go = r => { if (r.openOrClosedShadowRoot) go(r.openOrClosedShadowRoot); for (const e of r.querySelectorAll("*")) { if (e.matches(what)) l.push(e); if (e.openOrClosedShadowRoot) go(e.openOrClosedShadowRoot) } }; go(n); return l }
const fields = n => all(n, "input,textarea,[contenteditable],[role=textbox],[role=searchbox],[role=spinbutton]").filter(field), seen = e => e.checkVisibility()
// A form that searches and does nothing else
const seeks = e => e.type === "search" || role(e) === "searchbox" || up(e).some(p => tag(p) === "search" || role(p) === "search") || marks(e).some(t => SEEKS.test(bare(t)))
const seeker = f => { const l = fields(f).filter(seen); return l.length < 4 && l.some(seeks) && !l.some(e => closed(e) || /^(email|tel)$/.test(e.type) || tag(e) === "textarea") && !all(f, BUTTONS).some(b => !field(b) && names(b).some(t => forbidden(t))) }

// ---- why she must not touch it, or ""
const PART = /^(form|dialog|main|section|article|aside|header|footer|nav|body)$/, PAYS = /(^|\.)(stripe|braintreegateway|adyen|squareup|squarecdn|klarna|mollie|worldpay|checkout|cybersource|spreedly|recurly|chargebee|bluesnap|paddle|razorpay|payu|authorize)\.[a-z.]+$/
const formOf = e => e.form || up(e).find(p => tag(p) === "form")
// A field for a card, or the frame of somebody who takes cards, closes the buttons of the whole page. Another secret one those of its form, and of the part of the page that has it and a button to go on, but not in an article beside it
function guarded(e) {
    const f = formOf(e); if (f && seeker(f)) return false
    const goes = b => { const [t] = names(b); return !field(b) && !choice(b) && seen(b) && t && !NO.test(bare(t)) && !/\b(show|hide|forgot|what|help|info|generate)\b/i.test(t) }, over = up(e)
    return fields(document).filter(x => seen(x) && closed(x)).some(x => card(x) || f && f === formOf(x) || over.includes(up(x).find(p => PART.test(tag(p)) && all(p, BUTTONS).some(goes))) && !over.some(p => /^(article|nav|aside)$/.test(tag(p)) && !up(x).includes(p)))
        || all(document, "iframe").some(x => { const r = x.getBoundingClientRect(), t = x.title + " " + x.name; let h = ""; try { h = new URL(x.src).hostname } catch {} return r.height > 20 && r.width > 20 && !/button/i.test(t) && (PAYS.test(h) || /\b(card|cvc|payment)\b.{0,12}\b(input|field|number|frame)/i.test(t)) })
}
// The words around it that ask about cookies, terms or somebody's data, or those of a small window of the page that asks about an act. Around a name that says nothing by itself, such as "OK", any words that do
function asked(e, plain) {
    const l = up(e).slice(1), over = l.find(p => tag(p) === "dialog" || /dialog/.test(role(p)) || p.getAttribute("aria-modal") === "true"), near = l.find(p => said(p, true).length > 19)
    const hangs = over || l.find(p => /fixed|sticky/.test(getComputedStyle(p).position)), has = (p, what, most) => { const t = p ? said(p, true) : ""; return t.length < most && what.test(bare(t).replace(FINE, " ")) && t.replace(/\d+(:\d\d)+/g, "…") }        // without a clock, which would be another question every second
    return has(near, ASKS, 1500) || has(hangs, ASKS, 4000) || (!plain ? has(over, NOT_HERS, 300) : over ? has(over, NOT_HERS, 1e5) : [hangs, near, l.at(-1)].map(p => has(p, NOT_HERS, 1500)).find(Boolean))
}
// A link that looks like a button is read like one, to its last word
const drawn = e => { const s = getComputedStyle(e); return parseFloat(s.paddingLeft) > 3 && (rgb(s.backgroundColor)?.[3] > .1 || parseFloat(s.borderTopWidth) > 0) && !e.querySelector("h1,h2,h3,h4,h5,h6,p,img") }
const FOR_YOU = "This one is for you to press: ", ACT = /^((log|sign)-?(out|off)|(un)?subscribe|delete|remove|cancel|confirm|accept|approve|pay|buy|purchase|checkout|vote)([-_](my[-_])?(order|purchase|payment|booking|account|subscription|item|now))?(\.\w+)?$/i, LEADS = /^\W*((go|proceed|continue) to )?check.?out\W*$/
function refused(e, most = 80) {
    const own = names(e), k = kind(e), press = k === "button" || k === "link"
    if (field(e) || tag(e) === "select") return closed(e) ? FOR_YOU + cut(own[0], most) : ""
    if (!own.length) return FOR_YOU + NAMELESS
    const u = k === "link" && /^https?:/.test(e.href) && !e.hasAttribute("onclick") && role(e) !== "button" && e.href.split("#")[0] !== location.href.split("#")[0] && new URL(e.href), look = u && drawn(e), leads = u && !look, plain = PLAIN.test(bare(own[0])), about = () => { const q = asked(e, plain); return q && `${own[0]} (${q})` }
    if (u && u.origin === location.origin && own.every(t => LEADS.test(bare(t))) && !guarded(e)) return ""        // the next page of the same shop asks for the address, and its buttons are judged there
    const around = up(e).slice(1).flatMap(p => p.matches("a[href],button,summary,label,[role=button],[role=link],[onclick]") ? names(p).filter(t => t.length < 200) : tag(p).includes("-") ? [flat(p.getAttribute("aria-label")), flat(p.title)] : [])        // a press reaches what it lies in, too
    const why = own.find(t => forbidden(t, leads, !u && press)) || around.find(t => forbidden(t, leads))
        || u && (ACT.test(u.pathname.split("/").filter(Boolean).pop() || "") || [...u.searchParams].some(([a, b]) => /^(do|act|action|cmd|op|task)$/i.test(a) && ACT.test(b))) && own[0]
        || !u && press && own.find(t => MONEY.test(t) && !RANGE.test(t))
        || u && (look || plain) && !NO.test(bare(own[0])) && !MORE.test(bare(own[0])) && about()
        || !u && (press || tick(e)) && !NO.test(bare(own[0])) && ((STRANGE.test(own[0]) || !KNOWN.test(up(e).find(p => p.lang)?.lang || "en") || press && guarded(e)) && own[0] || !MORE.test(bare(own[0])) && (about() || tick(e) && ASKS.test(bare(own.join(" "))) && own[0]))
    return why ? FOR_YOU + cut(why, most) : ""
}
// ---- for desk, which knows nothing of pages: what a press or a key would reach there, and which name of it makes it the person's
const none = { name: "", why: "" }, NAMELESS = "something without a name", frame = e => /^(i?frame|object|embed)$/.test(tag(e))        // in there desk has to look for itself
// What it costs may change while the person is asked: the amounts in the nearest part of the page that has any
const sums = e => { const p = up(e).find(p => MONEY.test(said(p))); return p ? said(p).match(new RegExp(MONEY, "gi")) : [] }, priced = (r, e) => r.why ? { ...r, sums: sums(e) } : r
const judged = e => priced({ name: cut(names(e)[0] || "", 90), names: names(e).slice(0, 9).map(n => cut(n, 90)), why: slides(e) ? names(e).find(t => forbidden(t)) || "" : field(e) || tag(e) === "select" ? "" : refused(e, 2000).replace(FOR_YOU, "") }, e)
const slides = e => e.type === "range" || role(e) === "slider"        // the arrows, Home and End move it
function reached(e) {
    const l = up(e), u = l.find(p => p.matches(USE) && !big(p) || tag(p) === "label" && p.control); if (u) return judged(tag(u) === "label" ? u.control : u)
    // A page can listen for a press on anything. What does shows it by the pointer, mostly
    const hot = l.filter((p, i) => l.slice(0, i + 1).every(q => getComputedStyle(q).cursor === "pointer")), t = [e, hot.at(-1)].filter(Boolean).map(p => said(p)), name = cut(t[0], 90)
    if (!t[0] && (hot.length || /^(canvas|img|svg|video)$/.test(tag(e)))) return { name, why: NAMELESS }
    return priced({ name, why: cut(t.find(t => hot.length ? forbidden(t, t.length > 80) : t.length < 80 && forbidden(t, t.split(" ").length > 3) && (t.split(" ").length < 4 || !/^(html|body|main)$/.test(tag(e)))) || "", 2000) }, e)        // beside a sentence of the page nothing is pressed
}
// ---- the page as a person sees it: its text, and what can be used, in the order of the page
const rgb = c => { const m = /^rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)$/.exec(c); return m && [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] }
const MOST = 200000, THINGS = 2000, STANDS = "(what stands in a field)", WHAT = { canvas: "a drawing", svg: "a drawing", video: "a video", img: "a picture without words" }
// What a page writes beside a field as its value: the choice of a list that it draws itself, or names with a button each to take them away again
function shown(inputs) {
    const l = new Set()
    for (const f of inputs) for (let p = f.parentElement, i = 0; p && i < 3 && /^(div|span|ul)$/.test(tag(p)); p = p.parentElement, i++) {
        const near = [...p.children].filter(c => !c.contains(f) && flat(c.textContent)); if (!near.length) continue
        for (const c of near) if (/^(div|span|ul|li)$/.test(tag(c)) && c.textContent.length < 200 && !c.querySelector("h1,h2,h3,h4,label,p,a,table,input,select,textarea,[role=option]") && !/listbox|menu/.test(role(c)) && !(c.id && ` ${f.getAttribute("aria-labelledby")} `.includes(` ${c.id} `))
            && (role(f) === "combobox" || all(c, "button,[role=button]").some(b => { const [t = "x"] = names(b); return /^(x|remove|delete|clear|take away|entfern|supprim|elimin|quitar)\b/i.test(t) }))) l.add(c)
        break
    }
    return l
}
function read() {
    const lines = [], things = []; let line = "", size = 0
    if (document.designMode === "on") return { lines: ["(The whole page is a field. What stands in it is not told)"], things }
    const end = () => { const t = flat(line).replace(/ (?=[,.;:!?]( |$))/g, ""); if (t && size < MOST) { lines.push(t); size += t.length } line = "" }
    const away = (n, s) => { if (s.opacity === "0" && !(tag(n) === "input" && TICK.test(n.type)) || parseFloat(s.fontSize) < 4 || /^rect\((0|1)px, (0|1)px/.test(s.clip) || /inset\((50|100)%/.test(s.clipPath)) return true
        if (s.overflowX === "visible" && !/absolute|fixed/.test(s.position)) return false
        const r = n.getBoundingClientRect(); return s.overflowX !== "visible" && (r.width <= 1 || r.height <= 1) || /absolute|fixed/.test(s.position) && r.width > 0 && (r.right + scrollX <= 0 || r.bottom + scrollY <= 0) }
    const add = (n, k, w, more = "") => { things.push(n); line += ` [${things.length}] ${k} "${cut(w, 90)}"${more} ` }, digits = t => t.replace(/\D/g, ""), inputs = document.body ? fields(document.body) : [], values = shown(inputs)
    const walk = (n, ground, font) => {
        if (size >= MOST || n.nodeType !== 1) return
        const t = tag(n); if (t === "iframe" || t === "frame") { if (n.checkVisibility() && n.getBoundingClientRect().height > 20) { let h = ""; try { h = new URL(n.src).hostname } catch {} line += ` (a frame${h && " of " + h}, not read) ` } return }
        if (SKIP.test(t)) return
        const s = getComputedStyle(n); if (s.display === "none" || s.display !== "contents" && away(n, s)) return
        if (values.has(n)) { line += ` ${STANDS} `; return }
        if (WHAT[t]) {        // what cannot be told is said to be there
            const r = n.getBoundingClientRect(), w = t === "img" ? n.alt : t === "svg" ? n.getAttribute("aria-label") || [...n.querySelectorAll("text")].map(x => x.textContent).join(", ") : "", a = cut(flat(w), t === "svg" ? 2000 : 80)
            if (a) line += t === "img" ? ` (picture: ${a}) ` : ` (drawing: ${a}) `; else if (r.width > 60 && r.height > 40 && !(t === "img" && n.hasAttribute("alt"))) line += ` (${WHAT[t]}) `
            return
        }
        if (n.getAttribute("aria-hidden") === "true" && digits(n.textContent)) {        // a price drawn in pieces, with the same once more in one piece for screen readers
            const same = [...n.parentElement?.children ?? []].find(x => x !== n && x.textContent.length < 25 && digits(x.textContent) === digits(n.textContent) && away(x, getComputedStyle(x))); if (same) { line += ` ${same.textContent} `; return }
        }
        const back = rgb(s.backgroundColor); ground = s.backgroundImage !== "none" ? null : back && back[3] > .9 ? back : back && back[3] > 0 ? null : ground
        const use = n.matches(USE) && !big(n)
        const cell = !n.matches(USE) && (s.display === "table-cell" || /^((grid)?cell|(row|column)header)$/.test(role(n))), block = !cell && !/^(inline|contents|inline-block|inline-flex)$/.test(s.display); if (block || t === "br") end()
        const row = line, from = lines.length; if (cell) line = ""
        if (/^h[1-6]$/.test(t)) line += "# "; if (t === "li") line += "- "
        if (t === "sup" || t === "sub") line += t === "sup" ? "^" : "_"; else if (!block && s.fontSize !== font) line += " "        // 10^6 is not 106, and a small 99 behind a 49 is no 4999
        if (use) {
            if (s.visibility !== "hidden" && n.getClientRects().length && things.length < THINGS) add(n, kind(n), names(n)[0] || "", (t === "select" ? " of: " + [...n.options].slice(0, 15).map(o => cut(flat(o.text), 30)).join(" | ") : box(n) && flat(n.textContent) ? " (something is chosen)" : "") + (n.disabled ? " (cannot be used now)" : ""))
        } else {
            const c = rgb(s.color), told = s.visibility !== "hidden" && !(c && (c[3] < .1 || ground && c.slice(0, 3).every((v, i) => Math.abs(v - ground[i]) < 10)))        // white on white is for nobody's eyes
            for (const x of t === "details" && !n.open ? n.querySelectorAll(":scope > summary") : inside(n)) if (x.nodeType === 3) line += told ? x.data : " "; else walk(x, ground, s.fontSize)
            if (t === "form" && seen(n) && seeker(n) && ![...n.elements].some(b => /^(submit|image)$/.test(b.type) && seen(b) && names(b).length)) add(n, "button", "Search")        // Enter in the field would do it, or a button without a name
        }
        if (cell) {        // one row of a table is one line, with its empty places
            end(); const own = lines.splice(from), first = !n.previousElementSibling
            if (own.length < 2 || own.join(" ").length < 90) line = row + (first ? "" : " | ") + own.join(" "); else lines.push(...[flat(row)].filter(Boolean), ...own)
        }
        if (block) end()
    }
    if (document.body) walk(document.body, /dark/.test(getComputedStyle(document.documentElement).colorScheme) ? null : [255, 255, 255, 1]); end()
    // A page can write beside a field what stands in it, such as a card with its number, or a letter as it will look
    const secrets = inputs.filter(closed).map(e => value(e).trim()).filter(v => v.length > 2).map(v => new RegExp([...v.replace(/[\s-]+/g, "")].map(c => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\s-]*"), "gi"))
    const own = inputs.filter(e => !closed(e) && !seeks(e) && mine.get(e) !== value(e)).flatMap(e => (e.isContentEditable ? e.innerText : value(e)).split("\n")).map(flat).filter(v => v.length > 7)
    return { lines: lines.map(t => own.reduce((a, v) => a.split(v).join(STANDS), secrets.reduce((a, r) => a.replace(r, STANDS), t))), things }
}
// The address without what a query or a sign-in put into it
function address() {
    const u = new URL(location.href); u.username = u.password = u.hash = ""
    for (const [k, v] of [...u.searchParams]) if (v && (/tok|code|key|sig|auth|sess|pass|pwd|otp|secret|state|ticket|hash|card|email|user/i.test(k) || v.length > 60)) u.searchParams.set(k, "…")
    u.pathname = u.pathname.split("/").map(p => /^(?=.*\d)(?=.*[a-z])[\w.~%=-]{24,}$/i.test(p) && !/[-_][a-z]{3,}[-_]/i.test(p) ? "…" : p).join("/")        // a link that signs somebody in
    return cut(decodeURI(u.href), 500)
}

let last = null, turn = 0; const load = [...crypto.getRandomValues(new Uint8Array(6))].map(b => b.toString(16).padStart(2, "0")).join("")
const mine = new WeakMap()        // what she wrote herself
// Whether the person has done something on this page. A key that only calls the Line or takes her window away is nothing yet
let hand = false, touched = false, asks = false, blocked = false
for (const v of ["input", "keydown", "pointerdown", "wheel"]) addEventListener(v, e => { touched ||= !hand && e.isTrusted && !/^(Shift|Control|Alt|AltGraph|Meta|OS|Super|Hyper|CapsLock|Escape)$/.test(e.key) }, { capture: true, passive: true })
addEventListener("DOMPopupBlocked", () => { blocked = true }, true)
const CHANGED = "The page changed. Look again", still = l => l.map(t => t.replace(/\d+/g, "#"))
// The thing with this number, if the page is still the one that she looked at: a clock may tick, one line may come or go
function thing(n, stamp) {
    const e = last?.stamp === stamp && last.things[n - 1]; if (!e) throw last?.stamp === stamp ? "There is no such number. Look again" : CHANGED
    const now = read(), old = new Map(); let other = 0
    for (const l of still(last.lines)) old.set(l, (old.get(l) || 0) + 1)
    for (const l of still(now.lines)) { const k = old.get(l) || 0; if (k) old.set(l, k - 1); else other++ }
    for (const k of old.values()) other += k
    if (!e.isConnected || !now.things.includes(e) || names(e).join("\n") !== last.names[n - 1] || other > Math.max(2, last.lines.length * .05)) throw CHANGED
    if (e.disabled) throw "It cannot be used now"
    const link = e.closest?.("a[href]"); if (link && yours(link.hostname)) throw YOURS
    const why = refused(e); if (why) throw why
    return e
}
// Where desk presses next, and why that was the person's when it asked. A button can change in the few ms until the press is here: what has become the person's since is not pressed
let told = null, held = ""
for (const v of ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "dblclick"]) addEventListener(v, e => {
    if (!told || !e.isTrusted || performance.now() > told.until || Math.hypot(e.clientX - told.x, e.clientY - told.y) > 2) return
    const { why } = reached(e.composedPath()[0]); if (why && why !== told.why) { e.preventDefault(); e.stopImmediatePropagation(); held = why }
}, true)
const words = {
    look() { if (asks) throw "The page asks something in a small window of its own. That one is for the person"; const r = read(); last = { stamp: load + "." + ++turn, lines: r.lines, things: r.things, names: r.things.map(e => names(e).join("\n")) }; return { title: cut(flat(document.title), 200), url: address(), text: r.lines.join("\n"), things: r.things.map((e, i) => ({ n: i + 1, kind: kind(e), words: cut(names(e)[0] || "", 90) })), stamp: last.stamp } },
    // Shows where her hand is: a gold frame for a moment, drawn without touching the page
    aim(n, stamp) {
        const e = thing(n, stamp); e.scrollIntoView({ block: "center", behavior: "instant" }); const l = [...(e.labels || [])], r = [...e.getClientRects()].find(r => r.width > 1 && r.height > 1)
        if (!r) throw "Nothing of it can be seen"
        const top = e.getRootNode().elementFromPoint(Math.min(Math.max(r.left + r.width / 2, 0), innerWidth - 1), Math.min(Math.max(r.top + r.height / 2, 0), innerHeight - 1))
        if (![e, ...l].some(x => x.contains(top))) throw "Something lies over it"
        const f = { outline: "3px solid light-dark(#8a6109, #e2bd6c)", outlineOffset: "3px" }; e.animate([f, f], 900); return {}
    },
    click(n, stamp) {
        const e = thing(n, stamp); if (field(e)) { e.focus(); return {} }
        const l = e.closest("a[href]"), to = l && (l.target || document.querySelector("base[target]")?.target); blocked = false
        if (to && /^https?:/.test(l.href) && !/^_(self|top|parent)$/i.test(to)) return { go: l.href }        // Firefox takes a new tab without a hand of the person for an advertisement
        setTimeout(() => { asks = hand = true; try { tag(e) === "form" ? e.requestSubmit() : e.click() } finally { asks = hand = false } }); return {}        // after the answer: a question of the page holds it back until somebody has answered
    },
    type(n, stamp, t) {
        const e = thing(n, stamp); if (tag(e) === "select") {
            const o = [...e.options].find(o => bare(o.text) === bare(t)); if (!o) throw "There is no such choice"
            if (forbidden(o.text, false, false)) throw FOR_YOU + cut(flat(o.text), 80)
            e.value = o.value; for (const v of ["input", "change"]) e.dispatchEvent(new Event(v, { bubbles: true })); return {}
        }
        if (!field(e)) throw "Nothing can be written there"
        if (tag(e) !== "textarea" && !e.isContentEditable) t = t.replace(/\s*\n\s*/g, " ")        // no Enter that would send it
        if (/^(date|time|month|week|datetime-local|number)$/.test(e.type)) { const like = document.createElement("input"); like.type = e.type; like.value = t.trim(); if (!like.value) throw "It does not take that, and is as it was. A day is written 2027-01-12, a time 16:30, a number without words"; t = like.value }
        hand = true; try {
            e.focus(); if (e.isContentEditable) getSelection().selectAllChildren(e); else e.select?.()
            if (!document.execCommand("insertText", false, t)) { if (!/^(input|textarea)$/.test(tag(e))) throw "Nothing can be written there"; e.value = t; for (const v of ["input", "change"]) e.dispatchEvent(new Event(v, { bubbles: true })) }
        } finally { hand = false }
        mine.set(e, value(e)); return {}
    },
    // A point of the window, counted in points of the desktop
    at(x, y, scale) {
        const z = scale / devicePixelRatio, px = x * z - mozInnerScreenX, py = y * z - mozInnerScreenY; told = null; if (px < 0 || py < 0 || px >= innerWidth || py >= innerHeight) return { out: true }
        let e = document, n; while ((n = (e.openOrClosedShadowRoot || e).elementFromPoint(px, py)) && n !== e) { e = n; if (!e.openOrClosedShadowRoot) break }
        if (e === document) return none; if (frame(e)) return { frame: true }
        const r = e.getBoundingClientRect(), q = { ...reached(e), at: [r.x, r.y, r.width, r.height].map(Math.round), held }; held = ""; told = { x: px, y: py, why: q.why, until: performance.now() + 3000 }; return q
    },
    // What Enter, space and this letter with Alt would press. In a text of several lines Enter may send it, as chats do
    keys(letter) {
        if (!document.hasFocus()) return { out: true }
        let e = document.activeElement, n; while ((n = e?.openOrClosedShadowRoot?.activeElement)) e = n
        if (e && frame(e)) return { frame: true }
        const alt = letter && all(document, "[accesskey]").find(a => a.accessKey.toLowerCase() === letter), r = { alt: alt ? judged(alt) : none, slide: e && slides(e) ? judged(e) : none, writes: false, lines: false, closed: false }
        const idle = !e || e === document.body || e === document.documentElement        // nothing is chosen, or only a box that is no button: a page can listen for the keys itself. Space only scrolls, mostly, but not in such a box
        const plays = w => !e.matches(USE) && w.why === NAMELESS && (/^(video|audio)$/.test(tag(e)) || all(e, "video,audio").length) ? none : w        // there space only stops it, or lets it go on
        if (idle || !up(e).some(p => p.matches(USE) && !big(p)) && !reached(e).why) return { ...r, enter: { name: "", why: NAMELESS }, space: idle ? none : plays({ name: "", why: NAMELESS }) }
        if (!e.matches(USE) || !field(e) && !tick(e)) return { ...r, enter: reached(e), space: plays(reached(e)) }
        const f = formOf(e), go = f && [...f.elements].find(b => /^(submit|image)$/.test(b.type)), chosen = e.getRootNode().getElementById?.(e.getAttribute("aria-activedescendant")), lines = tag(e) === "textarea" || e.isContentEditable && e.getAttribute("aria-multiline") !== "false"
        const near = f || up(e).slice(1).find(p => PART.test(tag(p))), send = lines && near && all(near, BUTTONS).filter(seen).map(judged).find(j => j.why)
        const alone = { name: "", why: "Enter in " + (names(e)[0] ? cut(names(e)[0], 60) : "a field") }
        return { ...r, writes: field(e), lines, closed: field(e) && closed(e), space: field(e) ? none : judged(e), enter: chosen ? judged(chosen) : lines ? send ? /^(body|main)$/.test(tag(near)) ? alone : send : e.isContentEditable ? alone : none : f && seeker(f) ? none : go ? judged(go) : tick(e) || seeks(e) ? none : alone }
    },
    blocked() { return { yes: blocked } }, hers() { return { yes: !touched } },
    // Until the page has been quiet for a moment, 2 seconds at most, or 4 while it has hardly a word on it
    quiet() { return new Promise(done => { const t0 = Date.now(); let t; const o = new MutationObserver(() => wait()), over = () => { o.disconnect(); clearTimeout(t); done({}) }, wait = () => { clearTimeout(t); const b = document.body, few = !b || b.textContent.length < 3000 && said(b).length < 30; t = setTimeout(over, Math.min(few ? 2500 : 300, Math.max(0, t0 + (few ? 4000 : 2000) - Date.now()))) }; o.observe(document, { subtree: true, childList: true, characterData: true }); wait() }) }
}
return Object.assign((word, ...a) => { try { if (yours(location.hostname)) throw YOURS; return words[word](...a) } catch (e) { return { error: typeof e === "string" ? e : "This page cannot be read from here" } } }, { yours, YOURS, flat, forbidden, secret })
})()
