// Reads a Meta Neural Band and tells Astrid Deck, over a private socket, where the forearm points and what the fingers do.
// It never moves this Mac's own pointer and never presses a key. The link to the band is the work of Kinesis (kinesis/, MIT):
// The band is claimed for this Mac here, once, with a sign-in on Meta's own page; the key made for it stays in the keychain.
//   Astrid Band <socket>    one JSON object per line, until the deck closes the socket
//   Astrid Band --check     checks itself with made-up signals, without a band
import AppKit
import Foundation
import OSLog
import WebKit
import simd

@MainActor final class Reader {
    static let screen = 1800.0  // points across our picture: at 45 points a degree, 40 degrees of arm go from edge to edge
    static let lateInput = 0.3  // seconds; on a crowded radio link the band's signals can come much later, and acting on them would be wrong
    private let say: ([String: Any]) -> Void
    private var aim = AirPointer(), home = PointerHome(), pace = PointerPacer(seconds: PointerPacer.playbackSeconds), clocks = ArrivalDelay(), swipes = GestureRouter()
    private var dials = ["index": PinchDial(), "middle": PinchDial()], held = Set<String>(), hand = BandHand.right, late = 0.0, lastAim = -Double.infinity
    private var at = SIMD2(0.5, 0.5), battery = -1
    var speed = PointerReach.standardSpeed, tall = 9.0 / 16

    init(say: @escaping ([String: Any]) -> Void) { self.say = say }
    func center() { at = [0.5, 0.5]; home.reset(); pace.clear(); aim.discard() }
    func letGo() { for f in held.sorted() { say(["up": f]) }; held.removeAll() }
    func reset() { letGo(); let a = AirPointer(); let t = aim.tuning, s = aim.steadiness; aim = a; aim.tuning = t; aim.steadiness = s; clocks.reset(); swipes.reset(); dials = ["index": PinchDial(), "middle": PinchDial()]; late = 0; center() }

    func receive(_ e: BandEvent) {
        let now = e.receivedAt
        switch e.payload {
        case .handedness(let h): hand = h; say(["hand": h.rawValue])
        case .battery(let v): if v != battery { battery = v; say(["battery": v]) }
        case .batteryStatus(let s): if let v = s?.level, v != battery { battery = v; say(["battery": v]) }
        case .gyro(let t, let v):
            late = clocks.measure(band: Double(t) / 1e6, host: now)
            guard late <= Self.lateInput else { letGo(); return }
            aim.receiveGyro(v, at: now - late)
            for f in ["index", "middle"] { if let d = dials[f]!.gyro(timestamp: t, values: v, now: now), held.contains(f) { say(["turn": [f, hand == .left ? -d : d]]) } }
        case .orientation(let t, let q):
            late = clocks.measure(band: Double(t) / 1e6, host: now)
            guard late <= Self.lateInput, let a = ForearmAim(quaternion: q, axis: ForearmAim.forearmAxis(for: hand)) else { return }
            aim.receive(a, at: now - late); lastAim = now
        case .gesture(let g): fingers(g, now)
        default: break
        }
    }
    private func fingers(_ g: BandGesture, _ now: Double) {
        let words = [g.action, g.derivedAction]
        if !g.synthetic, dials[g.finger] != nil {
            let up = words.contains { ["release", "buttonRelease", "buttonHoldRelease"].contains($0) }, down = !up && words.contains { ["press", "buttonPress"].contains($0) } && !words.contains("buttonHold")
            guard up || down, late <= Self.lateInput || up else { return }
            // The dial of Kinesis listens to the index finger only; each finger has a dial of its own here.
            dials[g.finger]!.gesture(BandGesture(sequence: g.sequence, timestampUs: g.timestampUs, finger: "index", action: up ? "release" : "press", receivedAt: now), now: now)
            if down ? held.insert(g.finger).inserted : held.remove(g.finger) != nil {
                if aim.approach != .tracking { aim.guardClick(at: now - late); pace.clear() }  // a pinch nudges the arm: that is not a movement
                say([down ? "down" : "up": g.finger])
            }
        } else if late <= Self.lateInput, case .swipe(let d)? = swipes.gesture(from: g, now: now) { say(["swipe": d.rawValue]) }
    }
    func frame(_ now: Double) {
        guard now - lastAim <= 0.15 else { pace.clear(); return }
        let size = SIMD2(Self.screen, Self.screen * tall), p = at * size / speed, arm = aim.aim.map { PointerReach.standard(for: hand).screenDegrees(SIMD2($0.azimuth, $0.elevation)) }
        for s in aim.timedMovement() ?? [] {
            var d = PointerReach.standard(for: hand).screenDegrees(s.step)
            if let arm { d = home.adjust(d, pointer: p, arm: arm, strength: aim.tuning.recentering) }
            pace.add(d * speed, at: s.time)
        }
        guard let move = pace.take(at: now) else { return }
        let to = at + move / size, new = simd_clamp(to, SIMD2(0, 0), SIMD2(1, 1))
        if let arm { for k in 0..<2 where new[k] != to[k] { home.rehome(axis: k, pointer: new * size / speed, arm: arm) } }
        if new != at { at = new; say(["at": [new.x, new.y]]) }
    }
}

/// Meta's own sign-in page in a window. Its real address stands in the title. The password goes to Meta only; what comes back is a session token.
@MainActor final class SignIn: NSObject, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate {
    private let log = Logger(subsystem: "astrid.band", category: "sign-in"); private var finishing = false
    var exchange: (String, String) async throws -> MetaSession = { try await MetaAuth.login(frlAccessToken: MetaAuth.decryptBlob($0, requestToken: $1)) }
    private var window: NSWindow?, tokens: MetaAuth.SSOTokens?, done: ((MetaSession?, String?) -> Void)?
    func open(_ done: @escaping (MetaSession?, String?) -> Void) {
        close(); self.done = done; finishing = false
        let edit = NSMenu(title: "Edit"); for (t, a, k) in [("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] { edit.addItem(withTitle: t, action: Selector((a)), keyEquivalent: k) }
        let menu = NSMenu(), item = NSMenuItem(); item.submenu = edit; menu.addItem(NSMenuItem()); menu.addItem(item); NSApp.mainMenu = menu  // without it a password manager could not paste
        Task {
            do {
                let t = try await MetaAuth.tokensQuery(); guard self.done != nil, let u = t.authEntryURL else { return }; show(t) { $0.load(URLRequest(url: u)) }
            } catch { finish(nil, error.localizedDescription) }
        }
    }
    func show(_ t: MetaAuth.SSOTokens, _ load: (WKWebView) -> Void) {
        tokens = t
        let c = WKWebViewConfiguration(); c.websiteDataStore = .nonPersistent()  // nothing of the visit is kept
        let v = WKWebView(frame: NSRect(x: 0, y: 0, width: 560, height: 680), configuration: c); v.navigationDelegate = self; v.uiDelegate = self
        let w = NSWindow(contentRect: v.frame, styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false); w.isReleasedWhenClosed = false; w.title = "Sign in with Meta"; w.contentView = v; w.delegate = self; w.center(); window = w; load(v); NSApp.activate(ignoringOtherApps: true); w.makeKeyAndOrderFront(nil)
    }
    func close() { let w = window; window = nil; tokens = nil; done = nil; w?.delegate = nil; w?.close() }
    private func finish(_ s: MetaSession?, _ why: String?) { let d = done; close(); d?(s, why) }
    func windowWillClose(_ n: Notification) { finish(nil, "The sign-in was closed.") }
    func webView(_ v: WKWebView, didCommit n: WKNavigation!) { window?.title = "Sign in with Meta: " + (v.url?.host ?? "") }
    enum Step: Equatable { case page, back(String), odd(String) }
    /// Meta's page hands the sign-in back through an address that is no web page. It is known by what it carries, a sealed answer and the token of this very sign-in, whatever the address is called.
    static func step(_ u: URL, _ native: String?) -> Step {
        let scheme = u.scheme?.lowercased() ?? "", c = URLComponents(url: u, resolvingAgainstBaseURL: false); var hash = URLComponents(); hash.percentEncodedQuery = c?.percentEncodedFragment
        let q = (c?.queryItems ?? []) + (scheme == "https" ? [] : hash.queryItems ?? []), get = { (n: String) in q.first { $0.name == n }?.value }
        if let native, let b = get("blob"), !b.isEmpty, MetaAuth.callbackMatches(get("token"), nativeSSOToken: native) { return .back(b) }
        return scheme == "https" || u.absoluteString == "about:blank" ? .page : .odd(scheme + "://" + (u.host ?? ""))
    }
    func webView(_ v: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let u = a.request.url else { decisionHandler(.cancel); return }
        switch SignIn.step(u, tokens?.nativeSSOToken) {
        case .page: decisionHandler(.allow)
        case .odd(let to): decisionHandler(.cancel); log.notice("Meta's page asked for \(to, privacy: .public)"); window?.title = "Meta's page asked for " + to + ", which is not known here"  // never silent: the name of the address, without what it carries
        case .back(let blob):
            decisionHandler(.cancel); guard let native = tokens?.nativeSSOToken, !finishing else { return }; finishing = true; log.notice("Meta handed the sign-in back"); window?.title = "Finishing the sign-in"
            Task { do { finish(try await exchange(blob, native), nil) } catch { log.error("The sign-in ended: \(error.localizedDescription, privacy: .public)"); finish(nil, error.localizedDescription) } }
        }
    }
    func webView(_ v: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? { if a.targetFrame == nil { v.load(a.request) }; return nil }
}

/// The way from "no band" to "steering": sign in, find, claim, connect, and connect again whenever the band comes back.
@MainActor final class Keeper {
    let say: ([String: Any]) -> Void, link: BandConnection, reader: Reader, store: MetaSessionStoring, saved: UserDefaults
    let signIn: (@escaping (MetaSession?, String?) -> Void) -> Void, client: (MetaSession) -> BandPairClient, known: (String) -> Bool, forgetKey: (String) -> Void, later: (Double, @escaping @MainActor () -> Void) -> Void
    var aiming = true, ending = false, busy = false, tries = 0, looks = 0, refused = 0, claiming = false, claimed = false, session: MetaSession?, found: [BandDevice] = [], again = false
    init(say: @escaping ([String: Any]) -> Void, link: BandConnection, reader: Reader, store: MetaSessionStoring, saved: UserDefaults, signIn: @escaping (@escaping (MetaSession?, String?) -> Void) -> Void, client: @escaping (MetaSession) -> BandPairClient, known: @escaping (String) -> Bool, forgetKey: @escaping (String) -> Void, later: @escaping (Double, @escaping @MainActor () -> Void) -> Void) {
        self.say = say; self.link = link; self.reader = reader; self.store = store; self.saved = saved; self.signIn = signIn; self.client = client; self.known = known; self.forgetKey = forgetKey; self.later = later
    }
    var address: String? { saved.string(forKey: "band") }
    private let log = Logger(subsystem: "astrid.band", category: "state")
    func tell(_ state: String, _ text: String) { log.notice("\(state, privacy: .public): \(text, privacy: .public)"); say(["state": state, "text": text.prefix(1).uppercased() + text.dropFirst()]) }

    func begin() {
        guard !ending, !busy, !claiming else { return }
        guard let a = address, known(a) else { tell("none", "This band is not set up yet"); return }
        tell("calling", "Looking for the band"); link.setMotionStreams(MotionStreams(gyro: true, orientation: aiming)); start(.connect(a))
    }
    func claim() {
        guard !ending, !claiming else { return }
        claiming = true; claimed = false; looks = 0; found = []; tries = 0
        if busy { link.stop() } else { enter() }  // the end of the connection leads on
    }
    private func enter() {
        session = store.restoreSession(); if session != nil { look(); return }
        tell("claiming", "Sign in on Meta's page")
        signIn { [self] s, why in guard claiming else { return }; if let s { store.saveSession(s); session = s; look() } else { failed(why ?? "The sign-in did not finish.") } }
    }
    private func look() { looks += 1; tell("claiming", "Hold the band's button for 3 seconds, until it flashes white"); start(.scan) }
    private func failed(_ why: String) { claiming = false; session = nil; tell("none", why) }
    func stopClaim() { guard claiming else { return }; claiming = false; session = nil; if busy { link.stop() } else { begin() } }
    func forget() { let a = address; claiming = false; if busy { link.stop() }; if let a { forgetKey(a) }; store.deleteSession(); saved.removeObject(forKey: "band"); reader.reset(); tell("none", "Forgotten on this Mac. Reset the band to use it elsewhere") }

    private func start(_ o: BandOperation) {
        busy = true
        do { try link.start(o) { [self] e in receive(e, o) } onEnd: { [self] e in busy = false; ended(e, o) } } catch { busy = false; ended(error, o) }
    }
    private func receive(_ e: BandEvent, _ o: BandOperation) {
        switch e.payload {
        case .devices(let d): found = d
        case .systemPairingPending: tell(claiming ? "claiming" : "calling", "macOS asks to pair with the band: allow it")
        case .ceremonyStage(let t): if claiming { tell("claiming", t.replacingOccurrences(of: "the band identity", with: "who the band is")) }
        case .ceremonyHTTP(let r): exchange(r)
        case .connected:
            if o.isEnrollment { claimed = true; tell("claiming", "Claimed. Connecting"); link.stop() } else { tries = 0; refused = 0; reader.center(); tell("on", "") }
        case .disconnected: reader.reset()
        default: if !claiming { reader.receive(e) }
        }
    }
    private func exchange(_ r: CeremonyHTTPRequest) {
        guard let s = session else { link.stop(); return }; let c = client(s)
        Task {
            do {
                switch r {
                case .pairRequest(let d): let p = try await c.pairRequest(d); try link.resumeCeremony(.pairRequest(signature: p.signature, receipt: p.receipt))
                case .pair(let d): let p = try await c.pair(d); try link.resumeCeremony(.pair(signature: p.signature, receipt: p.receipt, devicePublicKey: p.devicePublicKey))
                }
            } catch { if error is MetaSessionInvalidError { store.deleteSession(); again = true } else { trouble = error.localizedDescription }; link.stop() }
        }
    }
    private var trouble: String?
    private func ended(_ e: Error?, _ o: BandOperation) {
        if ending { return }
        reader.reset()
        if !claiming {
            if case .connect = o { reconnect(e) } else { begin() }
            return
        }
        switch o {
        case .scan:
            if let e { failed(e.localizedDescription) }
            else if let b = found.first { saved.set(b.address, forKey: "band"); tell("claiming", "Found \(b.name)"); start(.enroll(b.address)) }  // the nearest comes first
            else if looks < 12 { look() } else { failed("No band showed up. Is another phone or the glasses holding it?") }
        case .enroll(let a):
            let why = trouble ?? e?.localizedDescription; trouble = nil
            if claimed || a.map(known) == true && why?.contains("confirm the connection") == true { claiming = false; claimed = false; session = nil; later(1) { [self] in begin() } }  // the key is made: from here on it is an ordinary connection
            else if again { again = false; enter() }
            else { failed(why ?? "The band could not be claimed.") }
        case .connect: enter()  // it was connected when claiming began
        }
    }
    private func reconnect(_ e: Error?) {
        let why = e?.localizedDescription ?? "The band went away"; tries += 1; refused = e is BandIdentityMismatchError ? refused + 1 : refused
        if refused > 1 { refused = 0; tell("none", "The band no longer trusts this Mac. Set it up again"); return }
        tell("calling", why.contains("Another Kinesis") ? "Kinesis holds the band. Quit it, then the band comes here" : why + (why.hasSuffix(".") ? "" : ".") + " Trying again")
        later(min(15, Double(tries) * 2)) { [self] in begin() }
    }
}

@MainActor final class Program {
    let out: FileHandle, signIn = SignIn(), link = NativeBandConnection()
    var keeper: Keeper!, reader: Reader!, begun = false, rest = Data(), timer: Timer?

    init(_ path: String) {
        signal(SIGPIPE, SIG_IGN)
        let s = socket(AF_UNIX, SOCK_STREAM, 0); var a = sockaddr_un(); a.sun_family = sa_family_t(AF_UNIX)
        guard path.utf8.count < 104 else { exit(2) }
        withUnsafeMutableBytes(of: &a.sun_path) { $0.copyBytes(from: Array(path.utf8)) }
        guard withUnsafePointer(to: &a, { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(s, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) } }) == 0 else { exit(3) }
        out = FileHandle(fileDescriptor: s)
        reader = Reader { [weak self] in self?.say($0) }
        keeper = Keeper(say: { [weak self] in self?.say($0) }, link: link, reader: reader, store: MetaSessionStore(service: "astrid.band.meta"), saved: .standard, signIn: { [signIn] in signIn.open($0) }, client: { MetaPairClient(session: $0) }, known: { BandIdentity.exists(for: $0) }, forgetKey: { BandIdentity.delete(for: $0) }, later: { t, f in DispatchQueue.main.asyncAfter(deadline: .now() + t) { MainActor.assumeIsolated(f) } })
        out.readabilityHandler = { h in let d = h.availableData; DispatchQueue.main.async { MainActor.assumeIsolated { program?.heard(d) } } }
        timer = Timer(timeInterval: 1 / 60, repeats: true) { _ in MainActor.assumeIsolated { guard let p = program, p.keeper.aiming, !p.keeper.ending else { return }; p.reader.frame(ProcessInfo.processInfo.systemUptime) } }
        RunLoop.main.add(timer!, forMode: .common)
    }
    func say(_ v: [String: Any]) { guard !keeper.ending, let d = try? JSONSerialization.data(withJSONObject: v) else { return }; do { try out.write(contentsOf: d + Data([10])) } catch { end() } }
    func heard(_ d: Data) {
        guard !d.isEmpty else { end(); return }
        rest += d
        while let i = rest.firstIndex(of: 10) {
            let v = (try? JSONSerialization.jsonObject(with: rest[rest.startIndex..<i])) as? [String: Any]; rest = Data(rest[rest.index(after: i)...])
            if let t = v?["tall"] as? Double, t > 0.2, t < 2 { reader.tall = t }
            if let t = v?["speed"] as? Double, PointerReach.speeds.contains(t) { reader.speed = t }
            if let on = v?["aim"] as? Bool, on != keeper.aiming { keeper.aiming = on; reader.center(); link.setMotionStreams(MotionStreams(gyro: true, orientation: on)) }  // half the radio traffic, needed for the pointer only
            if let on = v?["claim"] as? Bool { on ? keeper.claim() : { signIn.close(); keeper.stopClaim() }() } else if v?["forget"] != nil { keeper.forget() } else if !begun { keeper.begin() }
            begun = true  // nothing is touched before the deck has spoken
        }
    }
    func end() { guard !keeper.ending else { return }; keeper.ending = true; timer?.invalidate(); signIn.close(); guard keeper.busy else { exit(0) }; link.stop(); DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { exit(0) } }
}

/// A band, a Meta server and a sign-in that exist only here.
@MainActor final class FakeLink: BandConnection {
    var ops: [String] = [], script: [String: [Result<[BandEvent.Payload], Error>]] = [:], event: ((BandEvent) -> Void)?, end: ((Error?) -> Void)?, got: [String] = []
    func start(_ o: BandOperation, onEvent: @escaping (BandEvent) -> Void, onEnd: @escaping (Error?) -> Void) throws {
        let n: String; switch o { case .scan: n = "scan"; case .connect(let a): n = "connect \(a)"; case .enroll(let a): n = "enroll \(a ?? "-")" }; ops.append(n); event = onEvent; end = onEnd
        let k = n.components(separatedBy: " ")[0]; guard var l = script[k], !l.isEmpty else { return }; let r = l.removeFirst(); script[k] = l
        switch r { case .success(let p): for q in p { onEvent(BandEvent(q)) }; if k == "scan" { finish(nil) }; case .failure(let e): finish(e) }
    }
    func finish(_ e: Error?) { let d = end; end = nil; event = nil; d?(e) }
    func stop() { finish(nil) }
    func setRawEMGEnabled(_ on: Bool) throws {}
    func setHandedness(_ h: BandHand) throws {}
    func resumeCeremony(_ c: CeremonyCompletion) throws { switch c { case .pairRequest(_, let r): got.append(r); event?(BandEvent(.ceremonyHTTP(.pair(CeremonyPairData(receipt: "mine", signature: Data([1])))))); case .pair(_, let r, _): got.append(r); event?(BandEvent(.connected)) } }
}
@MainActor final class FakeStore: MetaSessionStoring { var s: MetaSession?; func hasSavedSession() -> Bool { s != nil }; func saveSession(_ x: MetaSession) { s = x }; func restoreSession() -> MetaSession? { s }; func deleteSession() { s = nil } }
struct FakeMeta: BandPairClient {
    let old: Bool
    func pairRequest(_ d: CeremonyPairRequestData) async throws -> MetaPairClient.Pending { if old { throw MetaSessionInvalidError(message: "old") }; return .init(signature: Data([1]), receipt: "pending") }
    func pair(_ d: CeremonyPairData) async throws -> MetaPairClient.Final { .init(signature: Data([2]), receipt: "final", devicePublicKey: nil) }
}
@MainActor func checkClaim() {
    let mine = MetaAuth.expectedCallbackToken(nativeSSOToken: "n"), step = { (t: String) in SignIn.step(URL(string: t)!, "n") }
    precondition(step("https://auth.meta.com/a?next=frl_login") == .page && step("about:blank") == .page && step("any-app://frl_login?token=\(mine)&blob=b%2B1") == .back("b+1") && step("fb-viewapp://x#token=\(mine)&blob=b") == .back("b"))
    precondition(step("fb-viewapp://frl_login?token=0123456789abcdef&blob=b") == .odd("fb-viewapp://frl_login") && step("other://place?blob=b") == .odd("other://place"), "someone else's answer is not taken")
    let link = FakeLink(), store = FakeStore(), d = UserDefaults(suiteName: "astrid.band.check")!; d.removePersistentDomain(forName: "astrid.band.check"); var said: [String] = [], keys = Set<String>(), signs = 0, waiting: [@MainActor () -> Void] = []
    let k = Keeper(say: { if let s = $0["state"] as? String { said.append(s) } }, link: link, reader: Reader { _ in }, store: store, saved: d, signIn: { signs += 1; $0(MetaSession(accessToken: signs == 1 ? "old" : "new", userID: "1"), nil) }, client: { FakeMeta(old: $0.accessToken == "old") }, known: { keys.contains($0) }, forgetKey: { keys.remove($0) }, later: { waiting.append($1) })
    func settle() { for _ in 0..<40 { RunLoop.main.run(until: Date().addingTimeInterval(0.005)); if !waiting.isEmpty { let w = waiting; waiting = []; w.forEach { $0() } } } }
    let band = BandDevice(address: "A", name: "Meta Band"), ask = BandEvent.Payload.ceremonyHTTP(.pairRequest(CeremonyPairRequestData(identity: BandIdentityInfo(deviceCertificate: Data(), serial: "x", secondaryCertificate: Data()), nonce: Data(), appPublicKey: Data())))
    k.begin(); precondition(said == ["none"] && link.ops.isEmpty, "nothing happens before someone asks for it")
    link.script = ["scan": [.success([.devices([])]), .success([.devices([band])]), .success([.devices([band])])], "enroll": [.success([ask]), .success([ask])], "connect": [.success([.connected])]]; keys = []
    k.claim(); settle(); precondition(signs == 2 && link.got == ["pending", "final"], "an old sign-in is asked for once more: \(signs) \(link.got)")
    precondition(link.ops == ["scan", "scan", "enroll A", "scan", "enroll A"], "\(link.ops)")
    keys = ["A"]; k.begin(); precondition(said.last == "on" && link.ops.last == "connect A" && !k.claiming, "\(said)")
    link.script = ["connect": [.failure(BandIdentityMismatchError("no")), .failure(BandIdentityMismatchError("no"))]]; link.finish(nil); settle(); precondition(said.last == "none", "a band that refuses twice needs setting up: \(said)")
    link.script = ["scan": [.failure(MetaAuthError(message: "Bluetooth is off"))]]; k.claim(); settle(); precondition(said.last == "none" && !k.claiming)
    k.forget(); precondition(keys.isEmpty && store.s == nil && d.string(forKey: "band") == nil); d.removePersistentDomain(forName: "astrid.band.check")
}

@MainActor func check() {
    var said: [[String: Any]] = [], seq: UInt64 = 0; let r = Reader { said.append($0) }; var t = 1000.0, az = 90.0, el = 0.0
    func turned(_ az: Double, _ el: Double) -> SIMD4<Double> { let q = simd_quatd(angle: (az - 90) * .pi / 180, axis: [0, 0, 1]) * simd_quatd(angle: el * .pi / 180, axis: [1, 0, 0]); return [q.real, q.imag.x, q.imag.y, q.imag.z] }
    func run(_ sec: Double, right: Double = 0, up: Double = 0, twist: Double = 0) {  // degrees a second
        for _ in 0..<Int(sec * 120) { t += 1 / 120; az -= right / 120; el += up / 120; let us = UInt64(t * 1e6); r.receive(BandEvent(.gyro(timestamp: us, values: SIMD3(up, twist, -right) / 0.07), at: t)); r.receive(BandEvent(.orientation(timestamp: us, values: turned(az, el)), at: t)); r.frame(t) }
    }
    func finger(_ f: String, _ a: String, _ also: String = "unknown") { seq += 1; r.receive(BandEvent(.gesture(BandGesture(sequence: seq, timestampUs: UInt64(t * 1e6), finger: f, action: a, derivedAction: also, receivedAt: t)), at: t)) }
    func place() -> [Double] { said.last { $0["at"] != nil }?["at"] as? [Double] ?? [0.5, 0.5] }
    func words() -> String { said.compactMap { v in v["down"].map { "down \($0)" } ?? v["up"].map { "up \($0)" } ?? v["swipe"].map { "swipe \($0)" } }.joined(separator: ", ") }
    run(1); precondition(said.isEmpty, "a resting arm moves nothing: \(said)")
    run(0.5, right: 20); run(0.3); var p = place(); precondition(p[0] > 0.6 && p[0] < 0.95 && abs(p[1] - 0.5) < 0.08, "right: \(p)")
    run(0.4, up: 12); run(0.3); precondition(place()[1] < p[1] - 0.05, "up: \(place())")
    p = place(); run(1, twist: 60); precondition(place() == p, "a twist is not a movement: \(p) \(place())")
    said = []; finger("index", "press", "buttonPress"); run(0.1); finger("index", "press", "buttonPress"); finger("index", "release"); finger("index", "tap", "singleTap"); precondition(words() == "down index, up index", words())
    said = []; run(0.5); finger("thumb", "left"); run(0.05); finger("thumb", "unknown", "buttonLeft"); precondition(words() == "swipe left", words())
    said = []; run(0.3); finger("middle", "press"); run(0.3); run(0.5, twist: 40); finger("middle", "release"); let sum = said.compactMap { ($0["turn"] as? [Any])?[1] as? Double }.reduce(0, +)
    precondition(abs(abs(sum) - 20) < 4 && said.contains { ($0["turn"] as? [Any])?[0] as? String == "middle" }, "turn: \(sum)")
    said = []; finger("index", "press"); t += 1; let us = UInt64((t - 0.9) * 1e6); r.receive(BandEvent(.gyro(timestamp: us, values: .zero), at: t)); precondition(words() == "down index, up index", "a late link lets go: \(words())")
    checkClaim()
    print("band ok, a turn to the right counts \(sum > 0 ? "up" : "down")")
}

var program: Program?
if CommandLine.arguments.dropFirst().first == "--check" { check() }
else if let path = CommandLine.arguments.dropFirst().first(where: { $0.hasPrefix("/") }) { let app = NSApplication.shared; app.setActivationPolicy(.accessory); program = Program(path); app.run() }
else { print("Astrid Band is started by Astrid Deck.") }
