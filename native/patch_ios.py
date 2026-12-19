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

# 3. Configure AppDelegate.swift for AVAudioSession + Quick Actions + koda:// URLs + WKScriptMessageHandler (WidgetKit sync!)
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
        for delay in [0.6, 1.8, 3.5] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
                self.installKodaWidgetBridge()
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

    # Also handle koda://shortcut/... inside existing application(_:open:options:) if Capacitor generated one!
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

    private func installKodaWidgetBridge() {
        guard !kodaWidgetBridgeInstalled,
              let vc = window?.rootViewController as? CAPBridgeViewController,
              let wv = vc.webView else { return }
        kodaWidgetBridgeInstalled = true
        wv.configuration.userContentController.add(KodaWidgetBridgeHandler.shared, name: "kodaIosWidget")
    }

    func application(_ application: UIApplication, performActionFor shortcutItem: UIApplicationShortcutItem, completionHandler: @escaping (Bool) -> Void) {
        dispatchKodaShortcut(shortcutItem.type)
        completionHandler(true)
    }

    private func dispatchKodaShortcut(_ itemType: String) {
        let act = itemType.replacingOccurrences(of: "com.koda.music.", with: "")
        guard let vc = window?.rootViewController as? CAPBridgeViewController else { return }
        vc.webView?.evaluateJavaScript("window.__kodaAppShortcut && window.__kodaAppShortcut('\\(act)');", completionHandler: nil)
    }
}

private class KodaWidgetBridgeHandler: NSObject, WKScriptMessageHandler {
    static let shared = KodaWidgetBridgeHandler()
    private let groupId = "group.com.koda.music"

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        let title = (body["title"] as? String) ?? "KODA Music"
        let artist = (body["artist"] as? String) ?? "KODA"
        let playing = (body["playing"] as? Bool) ?? false
        let coverUrl = (body["cover"] as? String) ?? ""
        let rawRecent = (body["recent"] as? [[String: Any]]) ?? []

        var recentOut: [[String: String]] = []
        var downloadJobs: [(String, String)] = []
        if !coverUrl.isEmpty { downloadJobs.append((coverUrl, "cover_current.jpg")) }

        for (idx, item) in rawRecent.prefix(4).enumerated() {
            let rTitle = (item["title"] as? String) ?? ""
            let rArtist = (item["artist"] as? String) ?? ""
            let rCov = (item["cover"] as? String) ?? ""
            let fname = "recent_\\(idx).jpg"
            recentOut.append(["title": rTitle, "artist": rArtist, "coverFile": fname])
            if !rCov.isEmpty { downloadJobs.append((rCov, fname)) }
        }

        let stateDict: [String: Any] = [
            "title": title,
            "artist": artist,
            "playing": playing,
            "recent": recentOut
        ]

        guard let jsonData = try? JSONSerialization.data(withJSONObject: stateDict) else { return }
        if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: groupId) {
            try? jsonData.write(to: dir.appendingPathComponent("widget_state.json"))
            let group = DispatchGroup()
            for (uStr, fname) in downloadJobs {
                guard let url = URL(string: uStr), uStr.hasPrefix("http") else { continue }
                group.enter()
                URLSession.shared.dataTask(with: url) { data, _, _ in
                    if let d = data, d.count > 400 {
                        try? d.write(to: dir.appendingPathComponent(fname))
                    }
                    group.leave()
                }.resume()
            }
            group.notify(queue: .main) {
                WidgetCenter.shared.reloadAllTimelines()
            }
        } else {
            UserDefaults(suiteName: groupId)?.set(jsonData, forKey: "koda_widget_state")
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
print("iOS WidgetKit Extension (3 widgets), AVAudioSession, Quick Actions & URL scheme applied cleanly!")
