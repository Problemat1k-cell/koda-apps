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
w_dir = "ios/App/KodaWidgets"
os.makedirs(w_dir, exist_ok=True)
shutil.copy("native/ios/KodaWidgets.swift", os.path.join(w_dir, "KodaWidgets.swift"))
shutil.copy("native/ios/KodaWidgetsInfo.plist", os.path.join(w_dir, "Info.plist"))
shutil.copy("native/ios/KodaWidgets.entitlements", os.path.join(w_dir, "KodaWidgets.entitlements"))

# 3. Configure AppDelegate.swift for AVAudioSession + Quick Actions + koda:// URLs + Dynamic AppGroup WidgetKit Bridge!
appdel_p = "ios/App/App/AppDelegate.swift"
if os.path.exists(appdel_p):
    src = open(appdel_p, "r", encoding="utf-8").read()
    for imp in ["import AVFoundation", "import WebKit", "import WidgetKit"]:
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
        for delay in [0.4, 1.4, 3.0, 6.0] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
                self.installKodaWidgetBridge()
                self.requestKodaWidgetSync()
            }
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

    private func installKodaWidgetBridge() {
        guard !kodaWidgetBridgeInstalled, let wv = findKodaWebView() else { return }
        kodaWidgetBridgeInstalled = true
        wv.configuration.userContentController.removeScriptMessageHandler(forName: "kodaIosWidget")
        wv.configuration.userContentController.add(KodaWidgetBridgeHandler.shared, name: "kodaIosWidget")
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

    private func embeddedAppGroups() -> [String] {
        guard let url = Bundle.main.url(forResource: "embedded", withExtension: "mobileprovision"),
              let raw = try? Data(contentsOf: url),
              let text = String(data: raw, encoding: .isoLatin1),
              let startRange = text.range(of: "<?xml"),
              let endRange = text.range(of: "</plist>") else {
            return []
        }
        let xmlStr = String(text[startRange.lowerBound..<endRange.upperBound])
        guard let xmlData = xmlStr.data(using: .utf8),
              let plist = try? PropertyListSerialization.propertyList(from: xmlData, options: [], format: nil) as? [String: Any],
              let ents = plist["Entitlements"] as? [String: Any],
              let groups = ents["com.apple.security.application-groups"] as? [String] else {
            return []
        }
        return groups
    }

    private func resolveAllGroupIDs() -> [String] {
        var ids: [String] = []
        for g in embeddedAppGroups() where !g.isEmpty && !ids.contains(g) {
            ids.append(g)
        }
        if let bid = Bundle.main.bundleIdentifier {
            let derived = "group.\\(bid)"
            if !ids.contains(derived) { ids.append(derived) }
        }
        if !ids.contains("group.com.koda.music") {
            ids.append("group.com.koda.music")
        }
        return ids
    }

    private func makeWidgetJpeg(from rawData: Data) -> Data? {
        guard let img = UIImage(data: rawData) else { return nil }
        let target = CGSize(width: 240, height: 240)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: target, format: format)
        let resized = renderer.image { _ in
            let w = img.size.width
            let h = img.size.height
            let scale = max(target.width / max(w, 1), target.height / max(h, 1))
            let drawW = w * scale
            let drawH = h * scale
            let rect = CGRect(x: (target.width - drawW) / 2, y: (target.height - drawH) / 2, width: drawW, height: drawH)
            img.draw(in: rect)
        }
        return resized.jpegData(compressionQuality: 0.85)
    }

    private func decodeDataUrl(_ s: String) -> Data? {
        guard s.hasPrefix("data:image/"), let comma = s.firstIndex(of: ",") else { return nil }
        let b64 = String(s[s.index(after: comma)...])
        return Data(base64Encoded: b64, options: .ignoreUnknownCharacters)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        let title = (body["title"] as? String) ?? "Моя волна"
        let artist = (body["artist"] as? String) ?? "KODA Music"
        let playing = (body["playing"] as? Bool) ?? false
        let coverUrl = (body["cover"] as? String) ?? ""
        let rawRecent = (body["recent"] as? [[String: Any]]) ?? []

        var recentOut: [[String: String]] = []
        var coverJobs: [(String, String)] = []
        if !coverUrl.isEmpty { coverJobs.append((coverUrl, "cover_current.jpg")) }

        for (idx, item) in rawRecent.prefix(4).enumerated() {
            let rTitle = (item["title"] as? String) ?? ""
            let rArtist = (item["artist"] as? String) ?? ""
            let rCov = (item["cover"] as? String) ?? ""
            let fname = "recent_\\(idx).jpg"
            recentOut.append(["title": rTitle, "artist": rArtist, "coverFile": fname])
            if !rCov.isEmpty { coverJobs.append((rCov, fname)) }
        }

        let stateDict: [String: Any] = [
            "title": title,
            "artist": artist,
            "playing": playing,
            "recent": recentOut
        ]

        guard let jsonData = try? JSONSerialization.data(withJSONObject: stateDict) else { return }
        let groupIds = resolveAllGroupIDs()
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

        // Immediate reload so track title & artist update instantly
        WidgetCenter.shared.reloadAllTimelines()

        let saveImageData: (Data, String) -> Void = { rawBytes, fname in
            guard let jpeg = self.makeWidgetJpeg(from: rawBytes) else { return }
            for dir in validDirs {
                try? jpeg.write(to: dir.appendingPathComponent(fname), options: .atomic)
            }
            for gid in groupIds {
                UserDefaults(suiteName: gid)?.set(jpeg, forKey: "koda_img_\\(fname)")
            }
        }

        let group = DispatchGroup()
        for (uStr, fname) in coverJobs {
            if uStr.hasPrefix("data:image/") {
                if let raw = decodeDataUrl(uStr) {
                    saveImageData(raw, fname)
                }
                continue
            }
            guard let url = URL(string: uStr), uStr.hasPrefix("http") else { continue }
            group.enter()
            URLSession.shared.dataTask(with: url) { data, _, _ in
                if let d = data, d.count > 400 {
                    saveImageData(d, fname)
                }
                group.leave()
            }.resume()
        }
        group.notify(queue: .main) {
            WidgetCenter.shared.reloadAllTimelines()
        }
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
print("iOS WidgetKit Extension v1.3.1 (Full-Color Liquid Glass Covers + Auto AppGroup + 240px Downscaler) applied cleanly!")
