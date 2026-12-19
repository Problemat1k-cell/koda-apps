import os, plistlib

# 1. Configure Info.plist (Background Audio + Portrait Lock + Dark OLED UI + Home Screen Long-Press Quick Actions!)
plist_p = "ios/App/App/Info.plist"
with open(plist_p, "rb") as f:
    pl = plistlib.load(f)

pl["UIBackgroundModes"] = ["audio"]
pl["CFBundleDisplayName"] = "KODA Music"
pl["UIUserInterfaceStyle"] = "Dark"
pl["UIStatusBarStyle"] = "UIStatusBarStyleLightContent"
pl["UISupportedInterfaceOrientations"] = ["UIInterfaceOrientationPortrait"]
pl["NSAppTransportSecurity"] = {"NSAllowsArbitraryLoads": True}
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

# 2. Configure AppDelegate.swift for AVAudioSession (.playback -> Lock Screen + Dynamic Island) + Quick Actions dispatch!
appdel_p = "ios/App/App/AppDelegate.swift"
if os.path.exists(appdel_p):
    src = open(appdel_p, "r", encoding="utf-8").read()
    if "import AVFoundation" not in src:
        src = "import AVFoundation\n" + src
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
        if let shortcut = launchOptions?[.shortcutItem] as? UIApplicationShortcutItem {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) {
                self.dispatchKodaShortcut(shortcut.type)
            }
        }
"""
    target = "return true"
    if "AVAudioSession.sharedInstance()" not in src and target in src:
        src = src.replace(target, audio_setup + "\n        " + target, 1)

    shortcut_methods = """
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
"""
    if "performActionFor shortcutItem" not in src:
        last_brace = src.rfind("}")
        if last_brace != -1:
            src = src[:last_brace] + shortcut_methods

    open(appdel_p, "w", encoding="utf-8").write(src)

# 3. Ensure LaunchScreen.storyboard has pure black #000000 background
sb_p = "ios/App/App/Base.lproj/LaunchScreen.storyboard"
if os.path.exists(sb_p):
    sb = open(sb_p, "r", encoding="utf-8").read()
    sb = sb.replace('systemColor="systemBackgroundColor"', 'red="0.0" green="0.0" blue="0.0" alpha="1" colorSpace="custom" customColorSpace="sRGB"')
    open(sb_p, "w", encoding="utf-8").write(sb)

print("iOS AVAudioSession, Quick Actions, portrait lock & pure-OLED launch applied cleanly!")
