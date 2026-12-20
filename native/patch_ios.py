import os, plistlib, shutil, subprocess

# 1. Configure Info.plist (Background Audio + Portrait Lock + Dark OLED UI + Quick Actions + koda:// URL scheme!)
plist_p = "ios/App/App/Info.plist"
with open(plist_p, "rb") as f:
    pl = plistlib.load(f)

pl["UIBackgroundModes"] = ["audio"]
pl["CFBundleDisplayName"] = "KODA Music"
pl["UIUserInterfaceStyle"] = "Dark"
pl["UIStatusBarStyle"] = "UIStatusBarStyleLightContent"
pl["UISupportedInterfaceOrientations"] = ["UIInterfaceOrientationPortrait"]
pl["NSAppTransportSecurity"] = {"NSAllowsArbitraryLoads": True}
pl["CFBundleURLTypes"] = [
    {
        "CFBundleTypeRole": "Editor",
        "CFBundleURLName": "com.koda.music",
        "CFBundleURLSchemes": ["koda"],
    }
]
pl["UIApplicationShortcutItems"] = [
    {
        "UIApplicationShortcutItemType": "com.koda.music.wave",
        "UIApplicationShortcutItemTitle": "Моя волна",
        "UIApplicationShortcutItemIconSymbolName": "waveform",
    },
    {
        "UIApplicationShortcutItemType": "com.koda.music.likes",
        "UIApplicationShortcutItemTitle": "Мне нравится",
        "UIApplicationShortcutItemIconSymbolName": "heart.fill",
    },
    {
        "UIApplicationShortcutItemType": "com.koda.music.search",
        "UIApplicationShortcutItemTitle": "Поиск",
        "UIApplicationShortcutItemIconSymbolName": "magnifyingglass",
    },
    {
        "UIApplicationShortcutItemType": "com.koda.music.offline",
        "UIApplicationShortcutItemTitle": "Открыть скачанное",
        "UIApplicationShortcutItemIconSymbolName": "arrow.down.circle.fill",
    },
]

with open(plist_p, "wb") as f:
    plistlib.dump(pl, f)

# 2. Copy Entitlements & WidgetKit Extension source files
shutil.copy("native/ios/App.entitlements", "ios/App/App/App.entitlements")
os.makedirs("ios/App/App/public", exist_ok=True)
if os.path.exists("www/app_offline.html"):
    shutil.copy("www/app_offline.html", "ios/App/App/public/app_offline.html")
if os.path.exists("www/index.html"):
    shutil.copy("www/index.html", "ios/App/App/public/index.html")
w_dir = "ios/App/KodaWidgets"
os.makedirs(w_dir, exist_ok=True)
shutil.copy("native/ios/KodaWidgets.swift", os.path.join(w_dir, "KodaWidgets.swift"))
shutil.copy("native/ios/KodaWidgetsInfo.plist", os.path.join(w_dir, "Info.plist"))
shutil.copy("native/ios/KodaWidgets.entitlements", os.path.join(w_dir, "KodaWidgets.entitlements"))

# 3. Configure AppDelegate.swift for AVAudioSession + Quick Actions + Triple-Layer WidgetKit Bridge!
appdel_p = "ios/App/App/AppDelegate.swift"
if os.path.exists(appdel_p):
    src = open(appdel_p, "r", encoding="utf-8").read()
    for imp in ["import AVFoundation", "import MediaPlayer", "import Network", "import WebKit", "import WidgetKit", "import Security", "import CryptoKit"]:
        if imp not in src:
            src = imp + "\n" + src

    audio_setup = """
        do {
            let audioSession = AVAudioSession.sharedInstance()
            try audioSession.setCategory(.playback, mode: .default, options: [])
            try audioSession.setActive(true)
        } catch {}
        application.beginReceivingRemoteControlEvents()
        window?.backgroundColor = UIColor.black
        NotificationCenter.default.addObserver(
            forName: AVAudioSession.interruptionNotification,
            object: nil,
            queue: .main
        ) { _ in
            try? AVAudioSession.sharedInstance().setActive(true)
        }
        NotificationCenter.default.addObserver(
            forName: UIApplication.didBecomeActiveNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            self?.installKodaWidgetBridge()
            self?.requestKodaWidgetSync()
        }
        NotificationCenter.default.addObserver(
            forName: UIApplication.willResignActiveNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            self?.installKodaWidgetBridge()
            self?.requestKodaWidgetSync()
        }
        NotificationCenter.default.addObserver(
            forName: UIApplication.didEnterBackgroundNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            self?.requestKodaWidgetSync()
        }
        self.configureKodaRemoteCommands()
        KodaOfflineShellManager.shared.startMonitoring()
        KodaOfflineShellManager.shared.refreshCachedShellInBackground()
        for delay in [0.4, 1.4, 3.0, 6.0] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
                self.installKodaWidgetBridge()
                self.configureKodaRemoteCommands()
                self.requestKodaWidgetSync()
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) {
            self.checkAndBootOfflineShellIfNeeded(forceOnTimeout: false)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
            self.checkAndBootOfflineShellIfNeeded(forceOnTimeout: false)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.2) {
            self.checkAndBootOfflineShellIfNeeded(forceOnTimeout: true)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 5.2) {
            self.checkAndBootOfflineShellIfNeeded(forceOnTimeout: true)
        }
        if let shortcut = launchOptions?[.shortcutItem] as? UIApplicationShortcutItem {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) {
                self.dispatchKodaShortcut(shortcut.type)
            }
        }
"""
    target = "return true"
    if "AVAudioSession.sharedInstance()" not in src and target in src:
        src = src.replace(target, audio_setup + "\n        " + target, 1)

    url_intercept = """        if url.scheme == "koda" {
            let act = url.lastPathComponent
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) {
                self.dispatchKodaShortcut(act)
            }
            return true
        }
"""
    open_sig = "func application(_ app: UIApplication, open url: URL, options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool {"
    if open_sig in src and 'url.scheme == "koda"' not in src:
        src = src.replace(open_sig, open_sig + "\n" + url_intercept, 1)

    widget_methods = """
    private var kodaWidgetBridgeInstalled = false
    private var kodaRemoteCommandsConfigured = false

    private func configureKodaRemoteCommands() {
        let rc = MPRemoteCommandCenter.shared()
        rc.skipBackwardCommand.isEnabled = false
        rc.skipForwardCommand.isEnabled = false
        rc.previousTrackCommand.isEnabled = true
        rc.nextTrackCommand.isEnabled = true
        rc.likeCommand.isEnabled = true
        rc.likeCommand.localizedTitle = "Нравится"
        rc.likeCommand.localizedShortTitle = "Нравится"
        guard !kodaRemoteCommandsConfigured else { return }
        kodaRemoteCommandsConfigured = true
        rc.likeCommand.addTarget { [weak self] _ in
            DispatchQueue.main.async {
                self?.findKodaWebView()?.evaluateJavaScript("window.__kodaNativeMediaAction && window.__kodaNativeMediaAction('like');", completionHandler: nil)
            }
            return .success
        }
    }

    private func findKodaWebView() -> WKWebView? {
        if let vc = window?.rootViewController as? CAPBridgeViewController, let wv = vc.webView {
            return wv
        }
        for scene in UIApplication.shared.connectedScenes {
            guard let ws = scene as? UIWindowScene else { continue }
            for win in ws.windows {
                if let vc = win.rootViewController as? CAPBridgeViewController, let wv = vc.webView {
                    return wv
                }
            }
        }
        return nil
    }

    private var kodaOfflineShellLoaded = false

    private func installKodaWidgetBridge() {
        guard !kodaWidgetBridgeInstalled, let wv = findKodaWebView() else { return }
        kodaWidgetBridgeInstalled = true
        wv.configuration.userContentController.removeScriptMessageHandler(forName: "kodaIosWidget")
        wv.configuration.userContentController.add(KodaWidgetBridgeHandler.shared, name: "kodaIosWidget")
        wv.configuration.userContentController.removeScriptMessageHandler(forName: "kodaOfflineLaunch")
        wv.configuration.userContentController.add(KodaOfflineLaunchHandler.shared, name: "kodaOfflineLaunch")
    }

    func loadOfflineShellIntoWebView(force: Bool = false) {
        guard let wv = findKodaWebView() else { return }
        if kodaOfflineShellLoaded && !force { return }
        guard var html = KodaOfflineShellManager.shared.loadBestOfflineHtml(),
              let baseUrl = URL(string: "https://koda-app-otv7.vercel.app/") else { return }
        let bootFlag = "<script>window.__kodaBootedOffline=true;</script>"
        if let headRange = html.range(of: "<head>") {
            html.insert(contentsOf: bootFlag, at: headRange.upperBound)
        } else {
            html = bootFlag + html
        }
        kodaOfflineShellLoaded = true
        wv.stopLoading()
        wv.loadHTMLString(html, baseURL: baseUrl)
    }

    func notifyWebViewOnlineRestored() {
        guard kodaOfflineShellLoaded else { return }
        DispatchQueue.main.async { [weak self] in
            self?.findKodaWebView()?.evaluateJavaScript("window.__kodaOnlineRestored && window.__kodaOnlineRestored();", completionHandler: nil)
        }
    }

    private func checkAndBootOfflineShellIfNeeded(forceOnTimeout: Bool) {
        guard !kodaOfflineShellLoaded, let wv = findKodaWebView() else { return }
        let isOff = KodaOfflineShellManager.shared.isOffline
        let curUrl = wv.url?.absoluteString ?? ""
        let looksStuckOrLocal = curUrl.isEmpty || curUrl == "about:blank" || curUrl.hasPrefix("capacitor://") || !wv.isLoading
        if isOff || forceOnTimeout || looksStuckOrLocal {
            wv.evaluateJavaScript("Boolean(document.getElementById('app'))") { [weak self] res, err in
                let hasApp = (err == nil) && ((res as? Bool) ?? false)
                if !hasApp {
                    if isOff || forceOnTimeout || !wv.isLoading {
                        self?.loadOfflineShellIntoWebView(force: false)
                    }
                }
            }
        }
    }

    private func requestKodaWidgetSync() {
        findKodaWebView()?.evaluateJavaScript("window.__kodaPushIosWidget && window.__kodaPushIosWidget();", completionHandler: nil)
    }

    func application(_ application: UIApplication, performActionFor shortcutItem: UIApplicationShortcutItem, completionHandler: @escaping (Bool) -> Void) {
        dispatchKodaShortcut(shortcutItem.type)
        completionHandler(true)
    }

    private func dispatchKodaShortcut(_ itemType: String) {
        let act = itemType.replacingOccurrences(of: "com.koda.music.", with: "")
        findKodaWebView()?.evaluateJavaScript("window.__kodaAppShortcut && window.__kodaAppShortcut('\\(act)');", completionHandler: nil)
    }
}

private class KodaWidgetBridgeHandler: NSObject, WKScriptMessageHandler {
    static let shared = KodaWidgetBridgeHandler()
    private let cloudEndpoint = "https://koda-app-otv7.vercel.app/api/library"
    private let kcService = "com.koda.music.widget.state"
    private let kcAccount = "latest"

    private func sha256Hex(_ text: String) -> String {
        let digest = SHA256.hash(data: Data(text.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    private func deviceKey() -> String {
        if let idfv = UIDevice.current.identifierForVendor?.uuidString, !idfv.isEmpty {
            return String(sha256Hex("koda_ios_w_\\(idfv)").prefix(32))
        }
        return ""
    }

    private func embeddedEntitlements() -> [String: Any] {
        guard let url = Bundle.main.url(forResource: "embedded", withExtension: "mobileprovision"),
              let raw = try? Data(contentsOf: url),
              let text = String(data: raw, encoding: .isoLatin1),
              let startRange = text.range(of: "<?xml"),
              let endRange = text.range(of: "</plist>") else {
            return [:]
        }
        let xmlStr = String(text[startRange.lowerBound..<endRange.upperBound])
        guard let xmlData = xmlStr.data(using: .utf8),
              let plist = try? PropertyListSerialization.propertyList(from: xmlData, options: [], format: nil) as? [String: Any],
              let ents = plist["Entitlements"] as? [String: Any] else {
            return [:]
        }
        return ents
    }

    private func resolveAppGroupIDs() -> [String] {
        let ents = embeddedEntitlements()
        var ids: [String] = []
        if let groups = ents["com.apple.security.application-groups"] as? [String] {
            for g in groups where !g.isEmpty && !ids.contains(g) { ids.append(g) }
        }
        if let bid = Bundle.main.bundleIdentifier {
            let derived = "group.\\(bid)"
            if !ids.contains(derived) { ids.append(derived) }
        }
        if !ids.contains("group.com.koda.music") { ids.append("group.com.koda.music") }
        return ids
    }

    private func resolveKeychainGroups() -> [String] {
        let ents = embeddedEntitlements()
        var groups: [String] = []
        if let kcList = ents["keychain-access-groups"] as? [String] {
            for raw in kcList where !raw.isEmpty {
                if raw.hasSuffix(".*") {
                    let prefix = String(raw.dropLast())
                    let shared = "\\(prefix)com.koda.music"
                    if !groups.contains(shared) { groups.append(shared) }
                } else if !groups.contains(raw) {
                    groups.append(raw)
                }
            }
        }
        if let team = ents["com.apple.developer.team-identifier"] as? String, !team.isEmpty {
            let derived = "\\(team).com.koda.music"
            if !groups.contains(derived) { groups.append(derived) }
        }
        return groups
    }

    private func writeKeychainState(_ data: Data, accessGroup: String?) {
        var delQuery: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: kcService,
            kSecAttrAccount as String: kcAccount
        ]
        if let grp = accessGroup, !grp.isEmpty {
            delQuery[kSecAttrAccessGroup as String] = grp
        }
        SecItemDelete(delQuery as CFDictionary)

        var addQuery = delQuery
        addQuery[kSecValueData as String] = data
        addQuery[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        SecItemAdd(addQuery as CFDictionary, nil)
    }

    private func makeWidgetJpeg(from rawData: Data) -> Data? {
        guard let img = UIImage(data: rawData) else { return nil }
        let target = CGSize(width: 220, height: 220)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: target, format: format)
        let resized = renderer.image { _ in
            let w = max(img.size.width, 1)
            let h = max(img.size.height, 1)
            let scale = max(target.width / w, target.height / h)
            let drawW = w * scale
            let drawH = h * scale
            let rect = CGRect(x: (target.width - drawW) / 2, y: (target.height - drawH) / 2, width: drawW, height: drawH)
            img.draw(in: rect)
        }
        return resized.jpegData(compressionQuality: 0.84)
    }

    private func decodeDataUrl(_ s: String) -> Data? {
        guard s.hasPrefix("data:image/"), let comma = s.firstIndex(of: ",") else { return nil }
        let b64 = String(s[s.index(after: comma)...])
        return Data(base64Encoded: b64, options: .ignoreUnknownCharacters)
    }

    private func pushCloudState(_ stateDict: [String: Any], completion: @escaping () -> Void) {
        let dk = deviceKey()
        guard !dk.isEmpty, let url = URL(string: cloudEndpoint) else {
            completion()
            return
        }
        let bodyObj: [String: Any] = [
            "action": "save_widget_state",
            "payload": [
                "device_key": dk,
                "state": stateDict
            ]
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: bodyObj) else {
            completion()
            return
        }
        var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 6.0)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = bodyData
        URLSession.shared.dataTask(with: req) { _, _, _ in
            completion()
        }.resume()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        let title = (body["title"] as? String) ?? "Моя волна"
        let artist = (body["artist"] as? String) ?? "KODA Music"
        let playing = (body["playing"] as? Bool) ?? false
        let liked = (body["liked"] as? Bool) ?? false
        DispatchQueue.main.async {
            let rc = MPRemoteCommandCenter.shared()
            rc.skipBackwardCommand.isEnabled = false
            rc.skipForwardCommand.isEnabled = false
            rc.likeCommand.isEnabled = true
            rc.likeCommand.isActive = liked
        }
        let coverUrlRaw = (body["cover"] as? String) ?? ""
        let coverHttp = coverUrlRaw.hasPrefix("http") ? coverUrlRaw : ""
        let rawRecent = (body["recent"] as? [[String: Any]]) ?? []

        var recentOut: [[String: Any]] = []
        var coverJobs: [(String, String)] = []
        if !coverUrlRaw.isEmpty { coverJobs.append((coverUrlRaw, "cover_current.jpg")) }

        for (idx, item) in rawRecent.prefix(4).enumerated() {
            let rTitle = (item["title"] as? String) ?? ""
            let rArtist = (item["artist"] as? String) ?? ""
            let rCov = (item["cover"] as? String) ?? ""
            let rHttp = rCov.hasPrefix("http") ? rCov : ""
            let fname = "recent_\\(idx).jpg"
            recentOut.append([
                "title": rTitle,
                "artist": rArtist,
                "coverFile": fname,
                "coverUrl": rHttp
            ])
            if !rCov.isEmpty { coverJobs.append((rCov, fname)) }
        }

        let stateDict: [String: Any] = [
            "title": title,
            "artist": artist,
            "playing": playing,
            "coverUrl": coverHttp,
            "updatedAt": Date().timeIntervalSince1970 * 1000.0,
            "recent": recentOut
        ]

        guard let jsonData = try? JSONSerialization.data(withJSONObject: stateDict) else { return }

        // Layer 1: App Groups
        let groupIds = resolveAppGroupIDs()
        var validDirs: [URL] = []
        for gid in groupIds {
            if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                validDirs.append(dir)
                try? jsonData.write(to: dir.appendingPathComponent("widget_state.json"), options: .atomic)
            }
            if let ud = UserDefaults(suiteName: gid) {
                ud.set(jsonData, forKey: "koda_widget_state")
            }
        }

        // Layer 2: Shared Keychain (works on ESign wildcard cert even without App Groups!)
        for kcGrp in resolveKeychainGroups() {
            writeKeychainState(jsonData, accessGroup: kcGrp)
        }
        writeKeychainState(jsonData, accessGroup: nil)

        WidgetCenter.shared.reloadAllTimelines()

        let group = DispatchGroup()

        // Layer 3: Cloud Sync (works on ANY cert even if App Groups AND Keychain are stripped!)
        group.enter()
        pushCloudState(stateDict) {
            group.leave()
        }

        // Also cache resized JPEGs in App Group if available
        if !validDirs.isEmpty {
            let saveImageData: (Data, String) -> Void = { rawBytes, fname in
                guard let jpeg = self.makeWidgetJpeg(from: rawBytes) else { return }
                for dir in validDirs {
                    try? jpeg.write(to: dir.appendingPathComponent(fname), options: .atomic)
                }
                for gid in groupIds {
                    UserDefaults(suiteName: gid)?.set(jpeg, forKey: "koda_img_\\(fname)")
                }
            }
            for (uStr, fname) in coverJobs {
                if uStr.hasPrefix("data:image/") {
                    if let raw = decodeDataUrl(uStr) { saveImageData(raw, fname) }
                    continue
                }
                guard let url = URL(string: uStr), uStr.hasPrefix("http") else { continue }
                group.enter()
                URLSession.shared.dataTask(with: url) { data, _, _ in
                    if let d = data, d.count > 400 { saveImageData(d, fname) }
                    group.leave()
                }.resume()
            }
        }

        group.notify(queue: .main) {
            WidgetCenter.shared.reloadAllTimelines()
        }
    }
}

private class KodaOfflineLaunchHandler: NSObject, WKScriptMessageHandler {
    static let shared = KodaOfflineLaunchHandler()
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async {
            if let appDel = UIApplication.shared.delegate as? AppDelegate {
                appDel.loadOfflineShellIntoWebView(force: true)
            }
        }
    }
}

private class KodaOfflineShellManager {
    static let shared = KodaOfflineShellManager()
    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "com.koda.music.netmon")
    private let remoteUrl = URL(string: "https://koda-app-otv7.vercel.app/")!
    private var started = false
    var isOffline: Bool = false

    private var cachedShellUrl: URL? {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appendingPathComponent("koda_app_shell.html")
    }

    func startMonitoring() {
        guard !started else { return }
        started = true
        monitor.pathUpdateHandler = { [weak self] path in
            let wasOff = self?.isOffline ?? false
            let off = (path.status != .satisfied)
            self?.isOffline = off
            if !off {
                self?.refreshCachedShellInBackground()
                if wasOff {
                    DispatchQueue.main.async {
                        if let appDel = UIApplication.shared.delegate as? AppDelegate {
                            appDel.notifyWebViewOnlineRestored()
                        }
                    }
                }
            }
        }
        monitor.start(queue: queue)
    }

    func refreshCachedShellInBackground() {
        var req = URLRequest(url: remoteUrl, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10.0)
        req.httpMethod = "GET"
        URLSession.shared.dataTask(with: req) { [weak self] data, resp, _ in
            guard let d = data, d.count > 100000,
                  let http = resp as? HTTPURLResponse, http.statusCode == 200,
                  let html = String(data: d, encoding: .utf8),
                  html.contains("<audio") && html.contains("KODA"),
                  let dst = self?.cachedShellUrl else { return }
            try? d.write(to: dst, options: .atomic)
        }.resume()
    }

    func loadBestOfflineHtml() -> String? {
        if let dst = cachedShellUrl,
           let d = try? Data(contentsOf: dst),
           d.count > 100000,
           let s = String(data: d, encoding: .utf8) {
            return s
        }
        if let bundled = Bundle.main.url(forResource: "app_offline", withExtension: "html", subdirectory: "public"),
           let d = try? Data(contentsOf: bundled),
           let s = String(data: d, encoding: .utf8) {
            return s
        }
        if let bundled2 = Bundle.main.url(forResource: "app_offline", withExtension: "html"),
           let d = try? Data(contentsOf: bundled2),
           let s = String(data: d, encoding: .utf8) {
            return s
        }
        return nil
    }
}
"""
    if "KodaWidgetBridgeHandler" not in src:
        last_brace = src.rfind("}")
        if last_brace != -1:
            src = src[:last_brace] + widget_methods

    open(appdel_p, "w", encoding="utf-8").write(src)

# 4. Ensure LaunchScreen.storyboard has pure black #000000 background
sb_p = "ios/App/App/Base.lproj/LaunchScreen.storyboard"
if os.path.exists(sb_p):
    sb = open(sb_p, "r", encoding="utf-8").read()
    sb = sb.replace('systemColor="systemBackgroundColor"', 'red="0.0" green="0.0" blue="0.0" alpha="1" colorSpace="custom" customColorSpace="sRGB"')
    open(sb_p, "w", encoding="utf-8").write(sb)

# 5. Wire KodaWidgetsExtension target into ios/App/App.xcodeproj using Ruby xcodeproj
subprocess.run(["ruby", "native/ios/add_widget_target.rb"], check=True)
print("iOS v1.3.5 (True Offline Shell + MPRemoteCommandCenter + Triple-Layer WidgetKit) applied cleanly!")
