import os, plistlib

# 1. Configure Info.plist (Background Audio + Portrait Lock + Dark OLED UI + Arbitrary Loads)
plist_p = "ios/App/App/Info.plist"
with open(plist_p, "rb") as f:
    pl = plistlib.load(f)

pl["UIBackgroundModes"] = ["audio"]
pl["CFBundleDisplayName"] = "KODA Music"
pl["UIUserInterfaceStyle"] = "Dark"
pl["UIStatusBarStyle"] = "UIStatusBarStyleLightContent"
pl["UISupportedInterfaceOrientations"] = ["UIInterfaceOrientationPortrait"]
pl["NSAppTransportSecurity"] = {"NSAllowsArbitraryLoads": True}

with open(plist_p, "wb") as f:
    plistlib.dump(pl, f)

# 2. Configure AppDelegate.swift for native iOS AVAudioSession (.playback) -> enables iPhone Lock Screen + Dynamic Island!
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
"""
    target = "return true"
    if "AVAudioSession.sharedInstance()" not in src and target in src:
        src = src.replace(target, audio_setup + "\n        " + target, 1)
    open(appdel_p, "w", encoding="utf-8").write(src)

# 3. Ensure LaunchScreen.storyboard has pure black #000000 background (zero white/grey flash!)
sb_p = "ios/App/App/Base.lproj/LaunchScreen.storyboard"
if os.path.exists(sb_p):
    sb = open(sb_p, "r", encoding="utf-8").read()
    sb = sb.replace('systemColor="systemBackgroundColor"', 'red="0.0" green="0.0" blue="0.0" alpha="1" colorSpace="custom" customColorSpace="sRGB"')
    open(sb_p, "w", encoding="utf-8").write(sb)

print("iOS AVAudioSession (Lock Screen + Dynamic Island), portrait lock & pure-OLED launch applied cleanly!")
