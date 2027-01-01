"""One account of mail: the line to its server (IMAP), a letter and its way out (SMTP), and what a mail is: its words, its files, its pile, and whether it holds a secret.

Taken over from the uConsole (deck/post.py) and mended. What kind of mail something is gets decided here: by who sent it, by what it says about itself, by Gmail's
own sorting, and by what the person put right before. No model has a part in it.

What stands in a mail was written by a stranger. Here it is only ever text: nothing is fetched for it, nothing of it is run, and names lose what hides or turns letters.
The password goes into login() and nowhere else. A `Trouble` is a sentence for the person; what a server said is in it only after it went through `said`."""
import binascii, datetime, email, email.policy, email.utils, hashlib, html, html.parser, imaplib, itertools, json, os, re, secrets, smtplib, socket, ssl, time, zoneinfo
from email.message import EmailMessage

# What only a real account can show (section 10, row 5 of the design), each with its second way behind it
RENEW = 28 * 60        # how long one waits in IDLE. If Google lets go earlier: 9 * 60
THREADS = True         # Google numbers the conversations (X-GM-THRID). False: by the first mail that `References` names
LABELS = True          # archive takes the label Inbox away, the bin is a label too. False: delete and expunge in the inbox, as deck/post.py:199, and move into the bin
NUMBER = True          # a letter that may have gone is looked for with rfc822msgid: in All Mail. False: by its Message-ID in the folder Sent

IMAP, SMTP = 'imap.gmail.com:993', 'smtp.gmail.com:465'
REFUSED = 'Google does not take the app password any more. Enter connects it again'
LIMIT, END = 30, 300                              # seconds: for one request; for the server to say that it has the whole letter
NEWEST, PART, HEAD, WHOLE = 1000, 24000, 30000, 2_000_000        # mails that are kept; of each text, of its head, and of a text that is opened, so many bytes
ADDRESS = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", re.ASCII)        # no letters that only look like others


class Trouble(RuntimeError): """It did not work, and why, for a person."""
class Refused(Trouble): """The password is not the right one any more."""
class Unclear(Trouble): """The letter may have gone or not. Nobody knows yet."""
class Unable(Trouble): """The server did not do this one thing."""
GONE = 'This mail is not there any more'


# ---- words

UNSEEN = '\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb\U000e0000-\U000e0fff'        # as in os/shell/hits.js
sound = lambda t: str(t).encode('utf-8', 'replace').decode()        # half a sign has no place in a database
def lettered(b, charset='utf-8'):
    """Bytes as letters. A mail can name a charset that does not exist or that is not its own: then as UTF-8, and if that gives mostly nonsense, as Windows wrote it."""
    for c in charset, 'utf-8', 'cp1252':
        try: t = b.decode(c, 'replace')
        except (LookupError, ValueError): continue
        if not (n := t.count('\ufffd', 0, -1)) or 2 * n <= sum(x > '\x7f' for x in t): break        # the last one can be cut in half
    return sound(t)
clean = lambda t: sound(re.sub(f'[\x00-\x08\x0b-\x1f\x7f-\x9f{UNSEEN}]', '', t.replace('\r\n', '\n')))
flat = lambda t: ' '.join(sound(re.sub(f'[{UNSEEN}]', '', re.sub(r'[\x00-\x1f\x7f-\x9f\u2028\u2029\u2800]', ' ', str(t)))).split())
def listing(l): return ' and '.join(filter(None, (', '.join(l[:-1]), l[-1])))
def full(n, a):
    """One address as people read it. formataddr turns a name that is not English into =?utf-8?b?...?=, and that is only for the way to the server."""
    n = flat(n); q = '"' * bool(email.utils.specialsre.search(n)); return f'{q}{email.utils.quote(n)}{q} <{a}>' if n else a
def host(u): return (re.match(r'https?://(?:[^/@?#]*@)?([^/:?#]+)', u, re.I) or ['', 'a page'])[1].removeprefix('www.')

class Words(html.parser.HTMLParser):
    """The words of a mail that is a web page. Nothing is fetched, and what is hidden from people is left out."""
    VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'wbr', 'area', 'base', 'col', 'source'}; BLOCK = {'p', 'div', 'tr', 'table', 'li', 'h1', 'h2', 'h3', 'h4', 'ul', 'ol', 'blockquote', 'section', 'article', 'br', 'hr', 'pre'}
    def __init__(w): super().__init__(convert_charrefs=True); w.out, w.deep, w.hidden, w.none, w.href, w.links = [], [], 0, False, '', []
    def handle_starttag(w, t, a):
        a = dict(a); s = re.sub(r'\s', '', a.get('style') or '').lower(); hid = t in ('style', 'script', 'title', 'template') or 'display:none' in s or 'visibility:hidden' in s or re.search(r'max-height:0(px)?(;|$)', s) is not None or 'hidden' in a
        if t in w.BLOCK: w.out.append('\n' if t in ('br', 'tr', 'li', 'div') else '\n\n')
        if t == 'li': w.out.append('- ')
        if t == 'blockquote': w.out.append('\x05')
        if t == 'a' and not w.hidden: w.href = a.get('href') or ''; w.at = len(w.out)
        if t in w.VOID: return
        w.deep.append((t, hid, w.none)); w.hidden += hid
        for n, of in re.findall(r'(?:^|;)font(?:-size)?:[a-z-]*([\d.]*)(em|%)?', s): w.none = bool(n and not n.strip('0.') or w.none and (of or not n and 'inherit' in s))        # letters of size 0, until something inside has a size of its own: so whole newsletters are built
    def handle_endtag(w, t):
        if t == 'a' and w.href:
            l = flat(''.join(w.out[w.at:]))
            if re.match(r'https?://', w.href, re.I) and l: w.links.append((l[:80], w.href))
            w.href = ''
        for i in range(len(w.deep) - 1, max(-1, len(w.deep) - 60), -1):        # not all the way down: a million tags inside each other would take hours
            if w.deep[i][0] == t: w.hidden -= sum(d[1] for d in w.deep[i:]); w.none = w.deep[i][2]; w.out += ['\x06' for d in w.deep[i:] if d[0] == 'blockquote']; del w.deep[i:]; break
        if t in w.BLOCK: w.out.append('\n')
    def handle_data(w, d): w.hidden or w.none or w.out.append(re.sub(r'[\s\x00-\x1f]+', ' ', d))
    def text(w):
        """What was quoted gets the same mark as in a mail of plain text."""
        out, deep = [], 0
        for l in ''.join(w.out).split('\n'): deep = max(0, deep + l.count('\x05')); out.append(('> ' if deep else '') + l.strip(' \x05\x06')); deep = max(0, deep - l.count('\x06'))
        return '\n'.join(out)

def content(kind, raw):
    """The text of a part as people read it, and its links: [(words, address)]"""
    if kind == 'html' or raw.lstrip()[:200].lower().startswith(('<!doctype html', '<html')): w = Words(); w.feed(raw); w.close(); t, l = w.text(), w.links
    else:
        l = []
        def named(m): l.append((host(m[0]), m[0])); return l[-1][0]
        t = re.sub(r'https?://[^\s<>")\]]*[^\s<>")\].,;:!?\']', named, raw)
    return re.sub(r'\n[ \t]*(\n[ \t]*)+', '\n\n', re.sub(r'[ \t]+', ' ', clean(t))).strip(), [(flat(a), sound(u)) for a, u in l if len(u) < 4000][:150]

WROTE = re.compile(r'^(On|Am|Le|El|Il|Op) .{4,300}(wrote|schrieb.{0,80}|a écrit|escribió|ha scritto|schreef.{0,80})\s?:$', re.I | re.S)
OUTLOOK = re.compile(r'^[ \t]*(?:-{2,} ?Original Message ?-{2,}[ \t]*$|_{20,}[ \t]*$|(?:From|Von|De) ?: .{1,300}\n+(?:.{1,300}\n+)?(?:Sent|Date|Gesendet|Datum|Enviado|Enviado el|Fecha|Envoyé) ?: )', re.I | re.M); FORWARDED = re.compile(r'(fwd?|wg|rv|tr) ?:', re.I)
def parted(t, subject=''):
    """What the sender wrote, and what stands below it from earlier mails. A forwarded mail is the message itself, not a quote."""
    m = None if FORWARDED.match(subject) else OUTLOOK.search(t); l = t.split('\n'); i = t.count('\n', 0, m.start()) if m else len(l); quoted = bool(m)
    while i and l[i - 1].lstrip().startswith(('>', '')[not l[i - 1].strip()]): i -= 1; quoted |= bool(l[i].strip())
    if not quoted: return t, ''
    for n in (1, 2, 3):
        if i >= n and WROTE.match(' '.join(l[i - n:i]).strip()): i -= n; break
    own = '\n'.join(l[:i]).strip(); return (own, '\n'.join(l[i:]).strip()) if own else (t, '')


# ---- which pile, and what is a secret

W = lambda s: re.compile(s, re.I)
PILES = ('answer', 'people', 'look', 'codes', 'dates', 'money', 'parcels', 'machines', 'news', 'social', 'offers', 'other')
CODES, PARCELS, MONEY, DATES, OFFERS, MACHINES = W(r'\b(verification|security|confirmation|login|sign[- ]?in|one[- ]time|access|authentication) (code|pin|link|alert|attempt)|\bcode is\b|\b(otp|2fa|passcode|two-factor)\b|password (reset|changed|was changed)|reset your password|new (sign[- ]?in|login|device)|verify your (e-?mail|account|identity)|confirm your e-?mail|magic link|temporary password'), W(r'\b(has )?(shipped|delivered|dispatched)\b|out for delivery|on (its|the) way|\btracking (number|id)\b|\b(package|parcel|delivery)\b.{0,40}\b(arriv|today|tomorrow|update|deliver)'), W(r'\b(invoice|bill|receipt|payment|transactions?|debit|credit card|dividend|deposit|(account|available) balance|loan|mutual fund|insurance|premium|refund|statement|billing|bill is|amount due|autopay|renewal|order (confirmation|#|number)|your order|purchase|payout|tax document)\b'), W(r'^(updated |canceled |cancelled |accepted: |declined: )?invitation|\b(flight|boarding pass|itinerary|reservation|booking|check-in|hotel|train ticket|e-?ticket|appointment|rescheduled?|calendar)\b'), W(r'\d+ ?% off|\b(sale|deals?|discount|coupon|promo|save \$?\d+|limited time|last chance|free shipping|black friday|special offer)\b'), W(r'\b(alert|cron|backup|uptime|incident|outage|build|pipeline|deploy(ment)?|pull request|merged|issue #?\d+|certificate|disk|raid|server|monitor(ing)?|unreachable|recovered|ci|workflow run|dependabot|cve-\d+)\b')
SITES = dict(machines=('github.com', 'gitlab.com', 'bitbucket.org', 'sentry.io', 'grafana.com', 'pagerduty.com', 'statuspage.io', 'cloudflare.com', 'digitalocean.com', 'uptimerobot.com', 'tailscale.com', 'docker.com', 'letsencrypt.org', 'hetzner.com', 'amazonaws.com', 'healthchecks.io'), social=('facebookmail.com', 'linkedin.com', 'instagram.com', 'x.com', 'twitter.com', 'redditmail.com', 'youtube.com', 'tiktok.com', 'discord.com', 'meetup.com', 'pinterest.com', 'nextdoor.com', 'mastodon.social', 'bsky.app', 'quora.com', 'snapchat.com', 'threads.net'), parcels=('ups.com', 'fedex.com', 'usps.com', 'dhl.com', 'informeddelivery.usps.com'))
ALARM = W(r'\b(fail(ed|ure|s)|declined|cancell?ed|overdue|past due|action (is )?(required|needed)|urgent|suspicious|unusual|unauthori[sz]ed|fraud|blocked|locked|suspended|expire[sd]?|expiring|unable to|(was|were) not|could ?n.?t|reminder|due (today|tomorrow|soon|on|in))\b')
MASS = ('feedback-id', 'x-ses-outgoing', 'x-sg-eid', 'x-mailgun-sid', 'x-mandrill-user', 'x-pm-message-id', 'x-msys-api', 'x-campaign', 'x-campaignid', 'x-sfmc-stack', 'x-marketoid', 'x-mailer-recptid', 'x-job', 'x-entity-ref-id', 'x-auto-response-suppress')        # only programs that send in bulk write these
ROBOT = W(r'^(no-?_?reply|do-?not-?reply|notifications?|notify|alerts?|mailer-daemon|postmaster|news(letter)?|updates?|info|support|billing|receipts?|orders?|service|team|hello|marketing|root|cron|automated|bounce|account|security)\b|no-?reply'); ASKS = W(r'[？؟]|\?[!?.,"\'”»)]{0,3}(?:\s|$)|\b(?:can|could|would|will) you\b|\blet (?:me|us) know\b|\bplease\b(?! (?:find|see|note|enjoy|greet|say hello))|\bwhat do you think\b|\bget back to (?:me|us)\b|\bwaiting for\b|\bneed (?:your|you to)\b|\brsvp\b|(?:^|[.!,;:\n] ?|\b(?:and|so|just|then) )(?:send|tell|give|call|text|write|show|bring|forward) (?:me|us)\b'
         r'|\bbitte\b(?! sch[oö]n)|\b(?:kannst|k[oö]nntest|w[uü]rdest|magst) du\b|\b(?:k[oö]nnen|k[oö]nnten|w[uü]rden) sie\b|\b(?:sag|gib|schick|schreib|bring|schicke|schreibe|bringe) (?:mir|uns)\b|\bmelde? dich\b|\bruf (?:mich|uns) an\b|\b(?:puedes|podr[ií]as|puede usted|podr[ií]a usted)\b|\b(?:m[aá]nda|env[ií]a|di|av[ií]sa|ll[aá]ma|dame|p[aá]sa)(?:me|nos)\b|\bnecesito (?:que|tu)\b|\bpor favor\b|\b(?:peux|pourrais|veux)-tu\b|\b(?:pouvez|pourriez)-vous\b|\btu (?:peux|pourrais) me\b|\b(?:envoie|dis|appelle|rappelle|donne|envoyez|dites|appelez|rappelez|donnez)-(?:moi|nous)\b|s.il (?:te|vous) pla[iî]t|\bmerci de me\b')
CODE = re.compile(r'(?<![\d.,$/-])(?:\b[A-Z]{1,3}-)?(\d{3}[ -]?\d{3}|\d{4,8})(?!\d|[.,/-]\d)'); NEAR = W(r'\b(code|pin|passcode|otp)\b')
# Marks of a secret, in English, German, Spanish and French, for text in small letters. Rather too much than too little.
# In any mail: a word for a code, a password or a lock and, in the same sentence, what looks like the secret itself. The first two are also the end of longer words
HINT = re.compile(r'(?P<code>codes?|c[oó]digos?|codice|clave)|(?P<word>passwor[td]|passphrase|kennwort|contrase[nñ]a|mot de passe)|(?P<number>pin|tan|otp|combinations?|kombination|combinaci[oó]n|combinaison)|(?P<short>pass|pw|pwd)|(?P<lock>(?:key ?|lock ?|schl[uü]ssel)(?:box|kasten|tresor)|safe|tresor|alarmanlage|alarm[ae]?|gate|door|buzzer|klingel|t[uü]r|tor|caja|portal|coffre|portail|cadenas|candado)')
NOT = re.compile(r'(?:zip|area|error|exit|status|postal|post|dress|qr|bar|en|de|building|source|country|promo|discount|coupon|product|colou?r|boarding)[ -]?$')
FIGURE = re.compile(r'(?<![\w.,/#$€£-])(?<!\d )(?:\d{4,8}|\d\d(?: \d\d){2}|\d{3}[ -]\d{3}|\d(?: \d){3,7})(?![\w%/-]|[.,]\d| ?[€$£]| \d)'); LIKE = FIGURE.pattern + r'|(?<![\w-])(?=[\w-]{0,30}\d)(?=[\w-]{0,30}[a-z])[\w-]{4,40}'; IS = r'(?:[:=,]|\b(?:is|are|was|ist|lautet|heißt|es|est)\b)\W{0,3}(?:\w{1,3} )?'; YEAR = r'(?:19|20)\d\d\b'
BEHIND = re.compile(rf'(?:[^\n.!?;]{{0,28}}?{IS}|\W{{0,3}})(?:{LIKE})'); BEFORE = re.compile(rf'(?:{LIKE}) (?:is|ist|es|est) [^\n.!?;]{{0,30}}$'); TOLD = re.compile(rf'(?! (?:manager|rule|field|form))[^\n.!?;]{{0,28}}?(?:[:=] ?\S|{IS}\S{{4,40}}?(?:[.,!)]? |[.,!)]?$))'); OPENS = re.compile(rf'[^\n.!?;]{{0,30}}?(?!{YEAR}){FIGURE.pattern}'); OPENED = re.compile(rf'(?!{YEAR}){FIGURE.pattern}[^\n.!?;]{{0,20}}$')
def holds(t):
    t = t.lower()
    for m in HINT.finditer(t):
        k, a, b = m.lastgroup, t[max(0, m.start() - 60):m.start()], t[m.end():m.end() + 70]
        if b[:1].isalnum() or k not in ('code', 'word') and a[-1:].isalnum() or k in ('code', 'short') and (NOT.search(a) or b.startswith((' postal', ' promo'))): continue
        if OPENS.match(b) or OPENED.search(a) if k == 'lock' else BEHIND.match(b) or BEFORE.search(a) or k == 'word' and TOLD.match(b): return True
    return DOOR.search(t) is not None
# Where a link leads that lets somebody in
DOOR = re.compile(r'[/._-](?:magic|verify|verification|confirm|activate|reset|otp|one-?time|passwordless|sso|sign-?in|log-?in|auth|callback|secret|invite)\b[^\s?#]{0,200}[/?#](?=[^\s/]{0,200}\d)[\w=&%.-]{6,}|[?&#](?:token|otp|ticket|magic|code|login|secret|pwd)=(?=[^\s&]{0,200}[a-z])[^\s&]{3,}')
# In what programs write: what the subject or the words of a link are about, what is said only beside a code, and a number that nothing explains
SIGN = re.compile(r'\b(?:sign(?:ing)?[- ]?(?:in|on|up)|log(?:ging)?[- ]?(?:in|on))\b|magic (?:link|code)|\b(?:your (?:\w+ )?|ihr |dein |tu |su |votre )(?:link|enlace|lien)\b|one[- ]time|temporary (?:pass|code|log|pin)|\bpass(?:word|code|key)|\b(?:reset|verif|activat|unlock|authenticat|authori[sz]|recover)|\bconfirm\b(?!.{0,20}(?:appointment|booking|order|reservation|visit))|\bmy address\b|back into|(?:backup|recovery|confirmation) (?:code|key|link)|\banmeld|einlogg|zugangsdaten|passw[oö]rt|kennwort|(?<!bestell)(?<!buchungs)(?<!auftrags)(?<!zahlungs)best[aä]tig|freischalt|freigabe|aktivier|registrier|contrase[nñ]a|\bclave\b|\bconfirmar?\b|\bactivar?\b|\bentrar\b|\bacceder\b|(?:iniciar|inicia|inicio de) sesi|restablec|recupera|mot de passe|connexion|se connecter|connectez|\b(?:valid|confirm|activ)e[rz]\b|r[eé]initialis|v[eé]rifi|\bacc[eé]der\b')
ASIDE = re.compile(r"without (?:a |your )?password|ohne passwort|sin contrase|sans mot de passe|(?:do ?n.t|do not|never|not) (?:share|forward|give)\b|did ?n.t (?:request|ask)\b|not (?:request|ask)|ignore (?:this|it)\b|(?:works?|opens?|valid|good|used?) (?:\w+ )?(?:once|one time)\b|(?:nicht|niemandem|niemanden) weiter|nicht angefordert|ignorieren|ignoriere|(?:nur|gilt) einmal|no l[ao] compart|no .{0,16}(?:solicita|pedid)|ignora (?:este|el)\b|(?:sirve|funciona|solo) .{0,10}una vez|ne .{0,12}(?:partagez|donnez)|pas .{0,16}(?:demand|origine)|ignorez|une (?:seule )?fois\b|(?:link|code|button|knopf|enlace|bot[oó]n|lien|bouton|\bit|\ber|\bsie|\bil|\belle)\b.{0,30}\b(?:expires?|ends|works|valid|good|within|innerhalb|gilt|g[uü]ltig|dura|caduca|vale|expire|valable)\b.{0,16}\b(?:minut|hour|stunde|hora|heure)")
ALONE = re.compile(r'(?m)^[^\w\n]{0,20}(?:\d(?:[ -]?\d){3,8}|(?=[A-Z-]*\d)[A-Z\d]{4,10})[^\w\n]{0,20}$|(?<![\w-])(?=[\d-]{0,12}[A-Z])(?=[A-Z-]{0,12}\d)[A-Z\d]{3,6}(?:-[A-Z\d]{3,6})+(?![\w-])'); OFF = W(r'unsubscri|preferences|opt.?out|in (your|a) browser')
KNOWN = W(r'(?:\b(?:order|invoice|tracking|shipment|parcel|customer|account|card|ending|ref|reference|booking|reservation|confirmation|flight|train|bus|room|suite|seat|ticket|case|issue|build|version|model|serial|zip|phone|call|tel|error|id|no|nr|contract|line|since|of|at|from|total|konto|karte|zug|ice|wagen|raum|zimmer|vertrag|pedido|factura|cliente|cuenta|tarjeta|reserva|tren|sala|contrato|commande|facture|client|colis|compte|carte|salle|contrat|rechnung\w*|bestell\w*|sendung\w*|\w+nummer)\b\W{0,3}(?:in|is|(?:number|nummer|n[uú]mero|num[eé]ro)\b)?|(?-i:, [A-Z][\w. ]{1,20}))\W{0,4}$'); COUNTED = re.compile(rf' ?(?:[a-z]+s|ms|kwh|gb|mb|km|eur|usd|uhr|people)\b| [A-Z]')
def bare(t):
    """Whether a number stands there that nothing explains: near the beginning, alone on its line, or as HX4-9QT. Whoever sends a code says little beside it."""
    return any(not KNOWN.search(t[max(0, m.start() - 40):m.start()]) and not COUNTED.match(t, m.end()) and not re.match(YEAR, m[0].strip()) for m in [*FIGURE.finditer(t[:600]), *ALONE.finditer(t)])

def robot(m): return bool(ROBOT.search(m['who'].partition('@')[0])) or m['auto'] or m['bulk']
def kind(m, learned, friends):
    """Which pile a mail belongs on. What the person has put right comes first. `friends`: whom they have written to themselves."""
    who, s, gmail = m['who'], m['subject'], m['gmail']; site = who.rpartition('@')[2]; both = f'{s} {m["text"][:160]}'; at = lambda k: any(site == d or site.endswith('.' + d) for d in SITES[k]); made = who not in friends and robot(m) or m['bulk']
    if k := learned.get(who) or learned.get('@' + site): return k
    if re.match(r'(mailer-daemon|postmaster)@', who): return 'look'        # a letter did not arrive
    if made and CODES.search(both) and not OFFERS.search(s): return 'codes'
    if at('machines'): return 'machines'
    if made and ALARM.search(s) and MONEY.search(both) and gmail != 'promotions' and not OFFERS.search(s): return 'look'
    if at('social') or gmail == 'social': return 'social'
    if at('parcels') or made and PARCELS.search(both) and gmail != 'promotions': return 'parcels'
    if DATES.search(s) and (made or m['ics']) and gmail != 'promotions' and not OFFERS.search(s): return 'dates'
    if made and MONEY.search(s) and gmail != 'promotions' and not OFFERS.search(s): return 'money'
    if made and not m['bulk'] and MACHINES.search(both): return 'machines'
    if gmail == 'promotions' or made and OFFERS.search(both): return 'offers'
    if m['bulk'] or gmail == 'forums': return 'news'
    if made: return 'other'
    return 'answer' if not m['mine'] and not m['doubt'] and ASKS.search(f'{s}\n{m["text"]}') else 'people'
def secret(m, text, links):
    """Whether a code or a sign-in link stands in it, whatever pile it lies on: Astrid gets only its sender and time then. `text` is all of it, also what is quoted."""
    head = ' '.join((m['name'], m['subject'], *(f['name'] for f in m['files']))); far = [(w.lower(), u.lower()) for w, u in links if not OFF.search(w)]
    if CODES.search(head) or holds(head) or holds(text) or any(DOOR.search(u) for _, u in far): return True
    s = m['subject'].lower(); return bool(robot(m) or FORWARDED.match(s)) and bool(CODES.search(text) and (m['files'] or FIGURE.search(text)) or not s.startswith(('re:', '[')) and SIGN.search(s) or ASIDE.search(text.lower()) or not m['bulk'] and (bare(f'{m["subject"]}\n{text}') or any(SIGN.search(w) for w, _ in far)))
def code(text):
    """The digits to copy: of all numbers the one that stands nearest to what says that there is a code."""
    text = text[:8000]; near = [m.start() for m in NEAR.finditer(text)]; got = min(CODE.finditer(text), key=lambda m: min(abs(m.start() - i) for i in near), default=None) if near and CODES.search(text) else None; return got[1] if got else ''


# ---- what the server says about a mail

TOKEN = re.compile(rb'(\()|(\))|"((?:[^"\\]|\\.)*)"|((?:[^\s()"\[]|\[[^\]]*\])+)', re.S)
def parsed(data):
    """What imaplib gives for FETCH, as one dict for each mail. It takes only the long texts out of it and leaves the rest as it came."""
    out, deep = [], []
    for d in data:
        raw, long = d if isinstance(d, tuple) else (d or b'', None)
        for a, b, quoted, word in TOKEN.findall(raw if long is None else raw[:raw.rindex(b'{')]):
            if a: deep.append([])
            elif b:
                if not deep: continue
                l = deep.pop()
                if deep: deep[-1].append(l)
                else: out.append({k.decode('ascii', 'replace').upper(): v for k, v in zip(l[::2], l[1::2]) if isinstance(k, bytes)})
            elif deep: deep[-1].append(re.sub(rb'\\(.)', rb'\1', quoted) if quoted or not word else None if word.upper() == b'NIL' else word)
        if long is not None and deep: deep[-1].append(long)
    return out

word = lambda b: flat(b.decode('utf-8', 'replace')).lower() if isinstance(b, bytes) else ''
def named(*lists):
    """The name of a file, also when it is written in one of the three ways to write letters that are not English."""
    for kind, l in lists:
        if not isinstance(l, list): continue
        t = ''.join(f'; {word(k)}={v if word(k).endswith("*") else json.dumps(v, ensure_ascii=False)}' for k, v in ((k, flat(v.decode('utf-8', 'replace'))) for k, v in zip(l[::2], l[1::2]) if isinstance(k, bytes) and isinstance(v, bytes)))
        m = email.message_from_string(f'{kind}{t}\n\n', policy=email.policy.default)
        if n := m.get_filename(): return n
    return ''
def leaves(n, k='', group=''):
    """The parts of a mail (BODYSTRUCTURE). `group` is the same for parts of which people see only one."""
    if isinstance(n[0], list):
        l = list(itertools.takewhile(lambda x: isinstance(x, list), n)); one = group or (word(n[len(l)]) == 'alternative' and (k or 'all')) or ''
        for i, x in enumerate(l, 1): yield from leaves(x, f'{k}.{i}'.lstrip('.'), one)
        return
    a, b, info = word(n[0]), word(n[1]), n[2]; size = int(n[6] or 0); put = next((x for x in n[7:] if isinstance(x, list) and x and word(x[0]) in ('attachment', 'inline')), [b'', None]); k = k or '1'
    name = named(('Content-Disposition: attachment', put[1] if len(put) > 1 else None), ('Content-Type: x/y', info)); info = dict(zip(map(word, info[::2]), info[1::2])) if isinstance(info, list) else {}
    if not name and a == 'message' and isinstance(n[7:8], list) and n[7:8] and isinstance(n[7], list) and len(n[7]) > 1: name = str(email.header.make_header(email.header.decode_header((n[7][1] or b'').decode('utf-8', 'replace')))) + '.eml'
    yield dict(k=k, kind=f'{a}/{b}'[:80], charset=c if re.fullmatch(r'[\w.:-]{1,40}', c := word(info.get('charset'))) else 'utf-8', enc=word(n[5]), size=size, group=group or k, away=word(put[0]) == 'attachment', cid=flat((n[3] or b'').decode('ascii', 'replace')).strip('<>'),
               name=(flat(name).replace('/', '-').lstrip('. -')[:120] or ('Picture.' + b if a == 'image' else 'Without a name')) if name or a != 'text' else '')
def parts(structure):
    """What belongs to the text, what is a file, and the invitation: {body, html, files, date}"""
    body, page, files, date = {}, None, [], None
    for p in leaves(structure):
        if p['kind'] in ('text/calendar', 'application/ics'): date = date or p
        if p['kind'] in ('text/plain', 'text/html') and not p['away'] and not p['name']:
            page = page or (p if p['kind'] == 'text/html' else None); old = body.get(p['group'])
            if not old or old['kind'] == 'text/plain' and old['size'] < 80 and p['kind'] == 'text/html': body[p['group']] = p        # so short, it only says: look at this in your browser
        elif p['name'] or p['kind'] not in ('text/calendar', 'text/x-amp-html'): files.append(p | {'size': p['size'] * 57 // 78 if p['enc'] == 'base64' else p['size'], 'name': p['name'] or 'Text.txt'})
    return dict(body=list(body.values()), html=page, files=files, date=date)
def unwrapped(enc, b):
    """A part as it came over the line, without its wrapping. Its end can be cut off."""
    if enc == 'base64': b = re.sub(rb'[^A-Za-z0-9+/]', b'', b); b = b[:len(b) - (len(b) % 4 == 1)]; return binascii.a2b_base64(b + b'=' * (-len(b) % 4))
    return binascii.a2b_qp(b) if enc == 'quoted-printable' else b
def decoded(p, raw): return lettered(unwrapped(p['enc'], raw), p['charset'])

def vouched(auth, who):
    """Whether the server found that a mail is from where it says. Only its own words count: somebody can call himself dmarc=pass@evil.example, or "); dmarc=pass (", and the server repeats that."""
    auth = re.sub(r'header\.b=[^;\s]*', '', auth); site = who.rpartition('@')[2]; near = lambda d: f'.{d}'.endswith('.' + site) or f'.{site}'.endswith('.' + d)
    return not auth or '"' not in auth and any(how == 'dmarc' or any(map(near, re.findall(r'(?:header\.(?:i=[^@\s]*@|d=)|smtp\.mailfrom=(?:[^@\s]*@)?)([\w.-]+)', beside))) for how, beside in re.findall(r'(?:^|;)\s*(dmarc|dkim|spf)=pass\b([^;]*)', re.sub(r'\([^()]*\)', ' ', auth)))
def about(head, page=''):
    """What the head of a mail says, and the look of its page."""
    m = email.message_from_string(lettered(head), policy=email.policy.default)
    def H(k, all_=False):
        try: return ', '.join(map(str, m.get_all(k, []) if all_ else [m.get(k) or '']))
        except Exception: return ''        # one odd line must not hide the others
    every = lambda k: H(k, True); one = lambda k: (email.utils.getaddresses([every(k)]) or [('', '')])[0]
    name, who = one('from'); back = one('reply-to')[1].lower(); auth = H('authentication-results').lower(); page = page.lower(); lots = lambda k: [[flat(n)[:80], flat(a).lower()[:120]] for n, a in email.utils.getaddresses([every(k)]) if ADDRESS.fullmatch(a)][:100]
    return dict(name=flat(name)[:80] or flat(who)[:80] or 'Without a sender', who=flat(who).lower()[:120], subject=flat(H('subject'))[:300], to=lots('to'), cc=lots('cc'), back=back if ADDRESS.fullmatch(back) else flat(who).lower()[:120], id=(re.findall(r'<[^<>\s]{1,300}>', H('message-id')) or [''])[0], refs=re.findall(r'<[^<>\s]{1,300}>', every('references') or every('in-reply-to')),
                bulk=bool(H('list-unsubscribe') or H('list-id') or H('precedence').lower() in ('bulk', 'list', 'junk')), auto=page.count('<table') > 2 or page.count('<img') > 2 or any(map(H, MASS)) or bool(re.search(r'bounce|sendgrid|amazonses|mailgun|mcsv|mta', H('return-path'), re.I)) or H('auto-submitted').lower() not in ('', 'no'),
                doubt='dmarc=fail' in auth or 'spf=fail' in auth and 'dkim=pass' not in auth, vouched=vouched(auth, flat(who).lower()), gmail='')


# ---- the line to the server

def door(address): h, p = address.rsplit(':', 1); return h, int(p)
def secure(): return ssl.create_default_context()
def said(text, *hide):
    """What a server said, short. Without it if anything of the password is in it: a strange server could give back what it got."""
    t = flat(text.decode('utf-8', 'replace') if isinstance(text, bytes) else text); bare = re.sub(r'\s', '', t).lower(); return '' if any(h and h.lower() in bare for h in hide) else t[:110]

class Line:
    """One connection, for one request at a time. An error of imaplib or of the network means: the line is dead, or the server said no."""
    def __init__(s, who, key, address, valid={}):
        s.at, s.valid = None, valid; s.i = imaplib.IMAP4_SSL(*door(address), ssl_context=secure(), timeout=LIMIT)
        for name, v in (('TCP_KEEPIDLE', 120), ('TCP_KEEPINTVL', 30), ('TCP_KEEPCNT', 4)): s.i.sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), v)        # the kernel's own first look comes after two hours
        s.i.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        try: s.i.login(who, key)
        except imaplib.IMAP4.abort: s.close(); raise
        except imaplib.IMAP4.error as e:
            s.close(); t = str(e).lower()
            if 'application-specific' in t: raise Refused('Google wants an app password with 16 letters, not the one you sign in with') from None
            if 'authenticationfailed' in t or 'invalid credentials' in t: raise Refused('Google did not take it. Look at the address and the 16 letters again') from None
            raise Trouble('The mail server does not let anybody in just now') from None
        s.gmail = 'X-GM-EXT-1' in s.i.capabilities; s.all = s.sent = s.bin = ''
        for l in s.ok(s.i.list()):
            m = re.match(rb'\((.*?)\) (?:"[^"]*"|NIL) (.+)$', l if isinstance(l, bytes) else b'')
            for flag, name in ((b'\\All', 'all'), (b'\\Sent', 'sent'), (b'\\Trash', 'bin')):
                if m and flag in m[1]: setattr(s, name, m[2].decode('ascii', 'replace'))
        s.folders = [s.all] if s.all else [f for f in ('INBOX', s.sent) if f]        # without All Mail: the inbox and what was sent
    @staticmethod
    def ok(r):
        if r[0] != 'OK': raise imaplib.IMAP4.error('no')
        return r[1]
    def close(s):
        try: s.i.shutdown()
        except (OSError, imaplib.IMAP4.error): pass
    def cut(s):
        """Wakes the thread that waits in it. Not SSLSocket.shutdown, which takes the line apart under its hands."""
        try: socket.socket.shutdown(s.i.sock, socket.SHUT_RDWR)
        except OSError: pass
    def select(s, folder, write=False, anew=False):
        """How many mails are in it, and which numbering of them holds. `valid` is the one that is known: under another one the same number is another mail."""
        if anew or s.at != (folder, write): s.at = None; n = int(s.ok(s.i.select(folder, not write))[0] or 0); s.now = n, int((s.i.response('UIDVALIDITY')[1] or [0])[-1] or 0); s.at = folder, write
        if not anew and s.valid.get(folder, s.now[1]) != s.now[1]: raise Trouble('The mail server has numbered its mails anew. Try again in a moment')
        return s.now
    def fetch(s, what, items, need, by='UID '):
        """{number: what was asked for}. A server also says unasked which marks changed, and may do that in the middle of an answer."""
        out = {}
        for m in parsed(s.ok(s.i.uid('FETCH', what, f'({items})') if by else s.i.fetch(what, f'({items})'))):
            if 'UID' in m: out.setdefault(int(m['UID']), {}).update(m)
        return {u: m for u, m in out.items() if any(k.startswith(need) for k in m)}
    @staticmethod
    def body(m): return next((v for k, v in m.items() if k.startswith('BODY[')), None) or b''
    def seek(s, *q): return [int(x) for x in b' '.join(x for x in s.ok(s.i.uid('SEARCH', *q)) if x).split()]
    def idle(s, most):
        """Sleeps until the server says that something changed, at most so long. Whether it did."""
        with s.i.idle(most) as l: got = [t for t, _ in l.burst(.3)]
        return bool({'EXISTS', 'EXPUNGE', 'FETCH', 'VANISHED'} & {*got, *(k for k in list(s.i.untagged_responses) if s.i.untagged_responses.pop(k))})        # also what came just before it was over

    def newest(s, folder):
        """The marks of the newest mails and of what is older and still in the inbox: {uid: (seen, answered, in the inbox, mine)}, the numbering, and the first of the newest."""
        ask = 'UID FLAGS' + ' X-GM-LABELS' * s.gmail, 'X-GM-LABELS' if s.gmail else 'FLAGS'; n, valid = s.select(folder, anew=True); out = s.fetch(f'{max(1, n - NEWEST + 1)}:*', *ask, by='') if n else {}; least = min(out, default=0)
        if s.gmail and folder == s.all:
            old = [u for u in s.seek('X-GM-RAW', '"in:inbox"')[-NEWEST:] if u < least]
            for i in range(0, len(old), 200): out |= s.fetch(','.join(map(str, old[i:i + 200])), *ask)
        return {u: s.marks(m, folder) for u, m in out.items()}, valid, least
    def marks(s, m, folder):
        """`mine` is what the server says was sent from here. What names the person as its sender is not enough: anybody can write that."""
        f, l = {word(x) for x in m.get('FLAGS') or []}, {word(x) for x in m.get('X-GM-LABELS') or []}; return '\\seen' in f, '\\answered' in f, '\\inbox' in l or folder == 'INBOX', '\\sent' in l or folder == s.sent
    def heads(s, folder, uids, bare=False):
        """What has to be known of some mails, each with the first part of its text. A mail that nobody can read is there too, without a sender. `bare`: without its parts."""
        s.select(folder); out = []; want = {}
        for u, r in s.fetch(','.join(map(str, uids)), 'UID FLAGS INTERNALDATE RFC822.SIZE ' + 'BODYSTRUCTURE ' * (not bare) + f'BODY.PEEK[HEADER]<0.{HEAD}>' + ' X-GM-LABELS X-GM-THRID X-GM-MSGID' * s.gmail, 'INTERNALDATE').items():
            try: p = parts(r['BODYSTRUCTURE'])
            except Exception: p = dict(body=[], html=None, files=[], date=None)
            seen, answered, inbox, mine = s.marks(r, folder); m = dict(uid=u, folder=folder, seen=seen, answered=answered, inbox=inbox, mine=mine, at=dated(r.get('INTERNALDATE')), msgid=int(r.get('X-GM-MSGID') or 0), thrid=int(r.get('X-GM-THRID') or 0), head=s.body(r), raw={}, **p); out.append(m)
            for q in {q['k']: q for q in [*m['body'], *([m['html']] if m['html'] else []), *([m['date']] if m['date'] else [])]}.values(): want.setdefault(q['k'], []).append(m)
        s.texts(want, PART)
        for m in out:
            try: s.known(m)
            except Exception: m |= dict(head=b'', raw={}, body=[], html=None, files=[], date=None); s.known(m); m |= dict(doubt=True, auto=True)        # one odd mail must not keep the others out
        if s.gmail and s.all == folder and out:        # what Gmail itself thinks
            for k in 'promotions', 'social', 'forums': mine = set(s.seek('UID', ','.join(map(str, uids)), 'X-GM-RAW', f'"category:{k}"')); [m.update(gmail=k) for m in out if m['uid'] in mine]
        return out
    def known(s, m):
        """What the head and the parts of one mail say."""
        m |= about(m['head'], decoded(m['html'], m['raw'].get(m['html']['k'], b'')) if m['html'] else ''); m['ics'] = decoded(m['date'], m['raw'].get(m['date']['k'], b''))[:64000] if m['date'] else ''; del m['head']
        m['thread'] = f'{m["thrid"]:x}' if THREADS and m['thrid'] else hashlib.sha256((m['refs'] or [m['id'] or f'{m["folder"]}{m["uid"]}'])[0].encode()).hexdigest()[:15]; s.read(m, PART)
    def texts(s, want, most):
        """Parts of text by their numbers: {number: [mails]}"""
        for k, l in want.items():
            got = s.fetch(','.join(str(m['uid']) for m in l), f'UID BODY.PEEK[{k}]<0.{most}>', 'BODY[')
            for m in l:
                if m['uid'] in got: m['raw'][k] = s.body(got[m['uid']])
    @staticmethod
    def read(m, most):
        """Makes words out of what came."""
        got = []
        for p in m['body']:
            try: got.append(content(p['kind'][5:], decoded(p, m['raw'].get(p['k'], b''))))
            except Exception: got.append(('This part cannot be read here', []))
        m['full'], m['links'] = '\n\n'.join(t for t, _ in got if t) if any(m[k] for k in ('body', 'files', 'date')) else 'This mail cannot be read here. Gmail shows it', [x for _, l in got for x in l][:150]; m['whole'] = all(p['size'] <= most for p in m['body']); m['text'] = parted(m['full'], m['subject'])[0][:4000]; del m['raw']
    def all_of(s, folder, l):
        """The whole text of mails of which only the first part is there: those of them that are still on the server. What is longer than any letter stays cut, and says so."""
        s.select(folder); want = {}
        for m in l: m['raw'] = {}; [want.setdefault(p['k'], []).append(m) for p in m['body']]
        s.texts(want, WHOLE); l = [m for m in l if all(p['k'] in m['raw'] for p in m['body'])]
        for m in l:
            s.read(m, WHOLE)
            if not m['whole']: m['whole'] = m['cut'] = True; m['full'] += '\n\nThis mail is very long, and the rest is left out here'
        return l
    def piece(s, folder, uid, k, at, most):
        """Some bytes of a part, as they came over the line."""
        s.select(folder); r = s.fetch(str(uid), f'UID BODY.PEEK[{k}]<{at}.{most}>', 'BODY[')
        if uid not in r: raise Trouble(GONE)        # and not an empty file
        return s.body(r[uid])
    def find(s, words):
        """Everything there ever was, in Google's own way of searching. The newest 40."""
        s.select(s.all or 'INBOX'); s.i.literal = words.encode(); return s.seek('CHARSET', 'UTF-8', 'X-GM-RAW' if s.gmail else 'TEXT')[-40:]
    def thread(s, number): s.select(s.all or 'INBOX'); return s.seek('X-GM-THRID', str(int(number, 16)))[-100:] if s.gmail and THREADS else []
    def went(s, number):
        """Whether a letter is among what was sent. None: nobody can tell, as Gmail shows neither All Mail nor what was sent."""
        if NUMBER and s.gmail and s.all: s.select(s.all, anew=True); return bool(s.seek('X-GM-RAW', f'"rfc822msgid:{number.strip("<>")}"'))
        if not s.sent: return None
        s.select(s.sent, anew=True); return bool(s.seek('HEADER', 'Message-ID', f'"{number}"'))
    def written_to(s):
        """To whom the person has written lately: these are people, whatever their mails look like. [(name, address)]"""
        if not s.sent: return []
        n, _ = s.select(s.sent); out = []
        for m in s.fetch(f'{max(1, n - 399)}:*', 'UID BODY.PEEK[HEADER.FIELDS (TO CC)]', 'BODY[', by='').values() if n else []:
            try: d = about(s.body(m)); out += [tuple(p) for p in d['to'] + d['cc']]
            except Exception: pass
        return out
    def mark(s, folder, uids, what, msgids=()):
        """archive, inbox, bin, back (out of the bin), read, unread, answered. Each may be done twice without harm, as a line can end after the server heard it."""
        for i in range(0, len(uids), 200):
            l = ','.join(map(str, uids[i:i + 200])); gm = msgids[i:i + 200]
            if what in ('read', 'unread', 'answered'): s.select(folder, True); s.ok(s.i.uid('STORE', l, '-FLAGS' if what == 'unread' else '+FLAGS', '(\\Answered)' if what == 'answered' else '(\\Seen)')); continue
            if what in ('bin', 'back') and not (s.bin and s.gmail): raise Trouble('This account has no bin that one can look into, so nothing was done')
            if what in ('archive', 'inbox') and not (s.all and s.gmail): raise Trouble('Gmail does not show All Mail to this computer, so nothing was done. In Gmail: Settings, Labels, All Mail, Show in IMAP')        # it would be out of sight, with no way back
            at = lambda f: (s.select(f, True), ','.join(str(u) for g in gm for u in s.seek('X-GM-MSGID', str(g))))[1]        # there they have other numbers
            if what == 'back' or what == 'archive' and not LABELS:
                if not (l := at(s.bin if what == 'back' else 'INBOX')):
                    if what == 'archive' or at('INBOX'): continue        # it is done already
                    raise Trouble(GONE)
            else: s.select(folder, True)
            if what == 'back': s.ok(s.i.uid('MOVE', l, 'INBOX'))
            elif LABELS and s.all: s.ok(s.i.uid('STORE', l, '-X-GM-LABELS' if what == 'archive' else '+X-GM-LABELS', '(\\Trash)' if what == 'bin' else '(\\Inbox)'))
            elif what == 'archive': s.ok(s.i.uid('STORE', l, '+FLAGS', '(\\Deleted)')); s.ok(s.i.uid('EXPUNGE', l))
            else: s.ok(s.i.uid('MOVE', l, s.bin) if what == 'bin' else s.i.uid('COPY', l, 'INBOX'))

def dated(b):
    try: return email.utils.parsedate_to_datetime(b.decode().strip().replace('-', ' ', 2)).timestamp()
    except (AttributeError, ValueError, TypeError, OverflowError): return 0.0


# ---- a letter

def people(t):
    """The addresses that somebody typed: [(name, address)]"""
    t = flat(t).rstrip(' ,'); l = [(flat(n), a) for n, a in email.utils.getaddresses([t]) if n or a]        # a field ends with a comma when somebody was picked
    for n, a in l:
        if not ADDRESS.fullmatch(a): raise Trouble(f"'{flat(a or n)[:40]}' is not a mail address")
    if t and not l: raise Trouble(f"'{t[:40]}' is not a mail address")
    return l
def number(who): return email.utils.make_msgid(domain=who.rpartition('@')[2])
def seal(d, who, name, files, path):
    """Writes the finished letter into a file: one line that says from whom and to whom, as Bcc stands nowhere else, then the bytes that go out. Gives their SHA-256.
    files: [(name, kind, where it lies)]. They are put in piece by piece, so 25 MB of them need no memory."""
    m = EmailMessage(policy=email.policy.SMTP); to, cc, bcc = (people(d[k]) for k in ('to', 'cc', 'bcc')); line = lambda l: ', '.join(email.utils.formataddr(p) for p in l); marks = []
    m['From'] = email.utils.formataddr((name, who)); m['To'] = line(to) or 'undisclosed-recipients:;'
    if cc: m['Cc'] = line(cc)
    m['Subject'] = flat(d['subject']); m['Date'] = email.utils.formatdate(localtime=True); m['Message-ID'] = d['number']
    if d.get('id'): m['In-Reply-To'] = d['id']; m['References'] = ' '.join([*d['refs'][:1], *d['refs'][1:][-18:], d['id']])
    m.set_content(sound(d['text']).rstrip() + '\n')
    if d.get('ics'): m.add_alternative(d['ics'], subtype='calendar', params={'method': 'REPLY'})
    for n, kind_, where in files:
        a, _, b = kind_.partition('/'); a, b = (a, b) if re.fullmatch(r'(application|audio|font|image|model|text|video)/[\w.+-]+', kind_, re.ASCII) else ('application', 'octet-stream'); mark = secrets.token_bytes(24); marks.append((binascii.b2a_base64(mark, newline=False) + b'\r\n', where)); m.add_attachment(mark, maintype=a, subtype=b, filename=n)
    sha = hashlib.sha256(); rest = m.as_bytes()
    with open(path, 'wb') as out:
        def put(b): out.write(b); sha.update(b)
        put(json.dumps({'from': who, 'to': list(dict.fromkeys(a.lower() for _, a in to + cc + bcc))}).encode() + b'\n')
        for mark, where in marks:
            before, rest = rest.split(mark, 1); put(before)
            with open(where, 'rb') as f:
                while b := f.read(57 * 4000): put(b''.join(binascii.b2a_base64(b[i:i + 57], newline=False) + b'\r\n' for i in range(0, len(b), 57)))
        put(rest); out.flush(); os.fsync(out.fileno())
    return sha.hexdigest()
def deliver(who, key, address, path):
    """Hands a sealed letter to the server, and gives the addresses that it does not take. Trouble: it has not gone, for certain. Unclear: the line ended after the last byte."""
    hide = key, binascii.b2a_base64(f'\0{who}\0{key}'.encode(), newline=False).decode(), binascii.b2a_base64(key.encode(), newline=False).decode()
    def no(t): t = said(t, *hide); return Trouble('It did not go out' + (f'. The mail server says: {t}' if t else '. Ctrl+Enter asks again'))
    with open(path, 'rb') as f:
        to = json.loads(f.readline())['to']; size = os.fstat(f.fileno()).st_size - f.tell(); s = None
        try:
            try:
                s = smtplib.SMTP_SSL(*door(address), local_hostname='localhost', context=secure(), timeout=LIMIT); s.login(who, key)
                c, t = s.mail(who, [f'size={size}'] if s.has_extn('size') else [])
                if c != 250: raise no(t)
                bad = [a for a in to if s.rcpt(a)[0] not in (250, 251)]
                if len(bad) == len(to): raise Trouble(f'It did not go out. The server does not know {listing(bad)}')
                c, t = s.docmd('DATA')
                if c != 354: raise no(t)
                while l := f.readlines(1 << 16): s.send(b''.join(b'.' + x if x[:1] == b'.' else x for x in l))        # until its last line is there, no server may take a letter
            except smtplib.SMTPAuthenticationError as e: raise Refused(REFUSED) if e.smtp_code in (534, 535) else no(e.smtp_error) from None
            except (OSError, smtplib.SMTPException): raise Trouble('Not connected, so it did not go out. Ctrl+Enter asks again') from None
            try: s.sock.settimeout(END); s.send(b'.\r\n'); c, t = s.getreply()
            except (OSError, smtplib.SMTPException): raise Unclear('Looking whether it went out') from None
            try: s.sock.settimeout(LIMIT); s.docmd('QUIT')        # whatever comes of it: the letter is there
            except (OSError, AttributeError, smtplib.SMTPException): pass
        finally: s and s.close()
    if 200 <= c < 300: return bad
    if 400 <= c < 600: raise no(t)
    raise Unclear('Looking whether it went out')


# ---- an invitation (text/calendar)

ZONES = {'Pacific': 'America/Los_Angeles', 'Mountain': 'America/Denver', 'US Mountain': 'America/Phoenix', 'Central': 'America/Chicago', 'Eastern': 'America/New_York', 'Atlantic': 'America/Halifax', 'GMT': 'Europe/London', 'W. Europe': 'Europe/Berlin', 'Central Europe': 'Europe/Budapest', 'Romance': 'Europe/Paris', 'E. Europe': 'Europe/Bucharest', 'FLE': 'Europe/Kiev', 'India': 'Asia/Kolkata', 'China': 'Asia/Shanghai', 'Singapore': 'Asia/Singapore', 'Tokyo': 'Asia/Tokyo', 'AUS Eastern': 'Australia/Sydney', 'UTC': 'UTC'}        # what Outlook calls them, without "Standard Time"
def event(ics):
    """The first event in it: {NAME: (what stands beside the name, value)}, and what it asks for. Of a series: the one without a RECURRENCE-ID."""
    method, all_, now, inner = '', [], None, 0
    for x in re.sub(r'\r?\n[ \t]', '', ics).splitlines():
        a, _, b = x.strip().upper().partition(':')
        if (a, b) == ('BEGIN', 'VEVENT'): now, inner = {}, 0; all_.append(now)
        elif (a, b) == ('END', 'VEVENT'): now = None
        elif a in ('BEGIN', 'END'): inner += 1 if a == 'BEGIN' else -1        # an alarm inside of it
        elif a == 'METHOD' and now is None: method = b
        elif now is not None and not inner and (m := re.match(r'([A-Z-]+)((?:;[^:;"]*(?:"[^"]*")?)*):(.*)$', x)): now.setdefault(m[1], (m[2], m[3].strip()))
    return next((e for e in all_ if 'RECURRENCE-ID' not in e), all_[0] if all_ else {}), method
plain = lambda v: flat(re.sub(r'\\([nN,;\\])', lambda m: ' ' if m[1] in 'nN' else m[1], v))
def moment(p):
    """(the time with its zone, whether it is a whole day)"""
    beside, v = p; z = re.search(r'TZID="?([^";:]+)', beside)
    if re.fullmatch(r'\d{8}', v): return datetime.datetime.strptime(v, '%Y%m%d').astimezone(), True
    t = datetime.datetime.strptime(v.rstrip('Z'), '%Y%m%dT%H%M%S')
    if v.endswith('Z'): return t.replace(tzinfo=datetime.UTC), False
    if not z: return t.astimezone(), False
    return t.replace(tzinfo=zoneinfo.ZoneInfo(ZONES.get(re.sub(' (Standard|Daylight) Time$', '', z[1]), z[1]))), False
DAYS = dict(MO='Monday', TU='Tuesday', WE='Wednesday', TH='Thursday', FR='Friday', SA='Saturday', SU='Sunday')
def rounds(start, rule, now):
    """The times of what comes every day or every week. The clock counts, not the hours in between, so it stays at 10:00 over a change of the clocks."""
    every = max(1, int(rule.get('INTERVAL', 1))); left = int(rule.get('COUNT', 10**6)); end = moment(('', rule['UNTIL']))[0] if 'UNTIL' in rule else None
    if end and len(rule['UNTIL']) == 8: end += datetime.timedelta(days=1)
    names = list(DAYS); days = {names.index(d) for d in rule.get('BYDAY', '').split(',') if d in names} or (set(range(7)) if rule['FREQ'] == 'DAILY' else {start.weekday()}); first = names.index(rule['WKST']) if rule.get('WKST') in names else 0; into = (start.weekday() - first) % 7
    n = 0 if 'COUNT' in rule else max(0, int((now - start.timestamp()) // 86400) - 40)
    for n in range(n, n + 4000):
        t = start + datetime.timedelta(days=n)
        if t.weekday() not in days or (n % every if rule['FREQ'] == 'DAILY' else (n + into) // 7 % every): continue
        if not left or end and t > end: return
        left -= 1; yield t
def invitation(ics, now=None):
    """What an invitation says: {title, when, ends, where, link, repeats}. A series shows its next time, `repeats` says in words how it goes on, "" when it does not. None when there is no time in it that can be trusted."""
    now = now or time.time(); e, method = event(ics)
    try:
        start, day = moment(e['DTSTART']); length = datetime.timedelta(days=1) if day else datetime.timedelta()
        if 'DTEND' in e: length = moment(e['DTEND'])[0] - start
        elif m := re.fullmatch(r'P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?)?', e.get('DURATION', ('', ''))[1]): w, d, h, i = (int(x or 0) for x in m.groups()); length = datetime.timedelta(weeks=w, days=d, hours=h, minutes=i)
        rule = dict(x.partition('=')[::2] for x in e.get('RRULE', ('', ''))[1].upper().split(';') if x); off = {moment((e['EXDATE'][0], x))[0] for x in e['EXDATE'][1].split(',')} if 'EXDATE' in e else set()
        again = 'repeats, see the mail' if rule else ''
        if rule.get('FREQ') in ('DAILY', 'WEEKLY') and not {'BYMONTH', 'BYMONTHDAY', 'BYSETPOS', 'BYHOUR'} & set(rule):
            every, what, days = int(rule.get('INTERVAL', 1)), 'day' if rule['FREQ'] == 'DAILY' else 'week', [DAYS[d] for d in rule.get('BYDAY', '').split(',') if d in DAYS]
            again = f'every {every} {what}s' if every > 1 else 'every ' + (listing(days) if len(days) > 1 else what); start = next((t for t in rounds(start, rule, now) if (t + length).timestamp() >= now and t not in off), start)
        text = ' '.join(plain(e[k][1]) for k in ('X-GOOGLE-CONFERENCE', 'X-MICROSOFT-SKYPETEAMSMEETINGURL', 'LOCATION', 'URL', 'DESCRIPTION') if k in e); links = re.findall(r'https://[^\s<>"\']+', text); link = next((u for u in links if re.search(r'(^|\.)(meet\.google\.com|zoom\.us|teams\.microsoft\.com|teams\.live\.com|webex\.com|meet\.[\w.-]+)$', host(u))), '')
        return dict(title=plain(e.get('SUMMARY', ('', ''))[1])[:200] or 'Without a title', when=start.timestamp(), ends=(start + length).timestamp(), where=plain(e.get('LOCATION', ('', ''))[1])[:200], link=link[:2000], repeats=again)
    except (KeyError, ValueError, OverflowError, TypeError, OSError): return None        # ZoneInfoNotFoundError is a KeyError
def answer(ics, who, name, yes):
    """(to whom, what the letter says of it, the answer for their calendar), or Trouble when it asks nothing."""
    e, method = event(ics); to = re.sub('(?i)^mailto:', '', e.get('ORGANIZER', ('', ''))[1])
    if method != 'REQUEST' or not ADDRESS.fullmatch(to) or 'UID' not in e: raise Trouble('This invitation wants no answer')
    how = 'ACCEPTED' if yes else 'DECLINED'; same = [f'{k}{e[k][0]}:{e[k][1]}' for k in ('UID', 'SEQUENCE', 'RECURRENCE-ID', 'DTSTART', 'DTEND', 'DURATION', 'RRULE', 'SUMMARY', 'ORGANIZER') if k in e]
    l = ['BEGIN:VCALENDAR', 'PRODID:-//Astrid OS//Mail//EN', 'VERSION:2.0', 'METHOD:REPLY', 'BEGIN:VEVENT', *same, time.strftime('DTSTAMP:%Y%m%dT%H%M%SZ', time.gmtime()), f'ATTENDEE;PARTSTAT={how};CN="{flat(name or who).replace(chr(34), "")}":mailto:{who}', 'END:VEVENT', 'END:VCALENDAR', '']
    fold = lambda x: '\r\n '.join(x[i:i + 60] for i in range(0, len(x) or 1, 60)); return to, plain(e.get('SUMMARY', ('', ''))[1])[:200], '\r\n'.join(map(fold, l))
