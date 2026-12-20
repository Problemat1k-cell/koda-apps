import WidgetKit
import SwiftUI
import UIKit
import Security
import CryptoKit

struct KodaRecentTrack: Codable {
    let title: String
    let artist: String
    let coverFile: String
    let coverUrl: String?
}

struct KodaSharedState: Codable {
    let title: String
    let artist: String
    let playing: Bool
    let coverUrl: String?
    let updatedAt: Double?
    let recent: [KodaRecentTrack]

    static let placeholder = KodaSharedState(
        title: "Моя волна",
        artist: "KODA Music",
        playing: false,
        coverUrl: nil,
        updatedAt: nil,
        recent: []
    )

    var hasRealData: Bool {
        if !recent.isEmpty { return true }
        let t = title.trimmingCharacters(in: .whitespacesAndNewlines)
        return !t.isEmpty && t != "Моя волна" && t != "KODA Music"
    }
}

private struct KodaCloudResponse: Codable {
    let ok: Bool?
    let state: KodaSharedState?
}

enum KodaSharedStore {
    private static let cloudBase = "https://koda-app-otv7.vercel.app/api/library"
    private static let kcService = "com.koda.music.widget.state"
    private static let kcAccount = "latest"

    static func sha256Hex(_ text: String) -> String {
        let digest = SHA256.hash(data: Data(text.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    static func deviceKey() -> String {
        if let idfv = UIDevice.current.identifierForVendor?.uuidString, !idfv.isEmpty {
            return String(sha256Hex("koda_ios_w_\(idfv)").prefix(32))
        }
        return ""
    }

    private static func embeddedEntitlements() -> [String: Any] {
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

    private static func candidateAppGroups() -> [String] {
        let ents = embeddedEntitlements()
        var ids: [String] = []
        if let groups = ents["com.apple.security.application-groups"] as? [String] {
            for g in groups where !g.isEmpty && !ids.contains(g) { ids.append(g) }
        }
        if let bid = Bundle.main.bundleIdentifier {
            let parts = bid.split(separator: ".")
            if parts.count > 2 {
                let derived = "group.\(parts.dropLast().joined(separator: "."))"
                if !ids.contains(derived) { ids.append(derived) }
            }
        }
        if !ids.contains("group.com.koda.music") { ids.append("group.com.koda.music") }
        return ids
    }

    private static func candidateKeychainGroups() -> [String] {
        let ents = embeddedEntitlements()
        var groups: [String] = []
        if let kcList = ents["keychain-access-groups"] as? [String] {
            for raw in kcList where !raw.isEmpty {
                if raw.hasSuffix(".*") {
                    let prefix = String(raw.dropLast())
                    let shared = "\(prefix)com.koda.music"
                    if !groups.contains(shared) { groups.append(shared) }
                } else if !groups.contains(raw) {
                    groups.append(raw)
                }
            }
        }
        if let team = ents["com.apple.developer.team-identifier"] as? String, !team.isEmpty {
            let derived = "\(team).com.koda.music"
            if !groups.contains(derived) { groups.append(derived) }
        }
        return groups
    }

    // Layer 1 (App Group) + Layer 2 (Shared Keychain via Team ID — works on ESign without App Groups!)
    static func loadLocalSharedState() -> KodaSharedState? {
        var best: KodaSharedState? = nil
        let consider: (KodaSharedState) -> Void = { cand in
            guard cand.hasRealData else { return }
            if best == nil || (cand.updatedAt ?? 0) >= (best?.updatedAt ?? 0) {
                best = cand
            }
        }

        // Layer 1: App Groups
        for gid in candidateAppGroups() {
            if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                let fileURL = dir.appendingPathComponent("widget_state.json")
                if let data = try? Data(contentsOf: fileURL),
                   let decoded = try? JSONDecoder().decode(KodaSharedState.self, from: data) {
                    consider(decoded)
                }
            }
            if let ud = UserDefaults(suiteName: gid),
               let data = ud.data(forKey: "koda_widget_state"),
               let decoded = try? JSONDecoder().decode(KodaSharedState.self, from: data) {
                consider(decoded)
            }
        }

        // Layer 2: Shared Keychain
        for kcGroup in candidateKeychainGroups() {
            if let st = readKeychainState(accessGroup: kcGroup) {
                consider(st)
            }
        }
        if let st = readKeychainState(accessGroup: nil) {
            consider(st)
        }
        return best
    }

    private static func readKeychainState(accessGroup: String?) -> KodaSharedState? {
        var query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: kcService,
            kSecAttrAccount as String: kcAccount,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        if let grp = accessGroup, !grp.isEmpty {
            query[kSecAttrAccessGroup as String] = grp
        }
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return try? JSONDecoder().decode(KodaSharedState.self, from: data)
    }

    // Fallback offline copy inside widget's own sandbox
    static func saveWidgetLocalCopy(_ state: KodaSharedState) {
        if let data = try? JSONEncoder().encode(state) {
            UserDefaults.standard.set(data, forKey: "koda_widget_last_cloud")
        }
    }

    static func loadWidgetLocalCopy() -> KodaSharedState? {
        guard let data = UserDefaults.standard.data(forKey: "koda_widget_last_cloud") else { return nil }
        return try? JSONDecoder().decode(KodaSharedState.self, from: data)
    }

    // Layer 3: Direct Cloud Sync via KODA API (works on ANY ESign cert even if App Group + Keychain are stripped!)
    static func fetchCloudState(timeout: TimeInterval = 4.5, completion: @escaping (KodaSharedState?) -> Void) {
        let dk = deviceKey()
        guard !dk.isEmpty, let url = URL(string: "\(cloudBase)?ios_widget=\(dk)") else {
            completion(nil)
            return
        }
        var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        req.httpMethod = "GET"
        URLSession.shared.dataTask(with: req) { data, _, _ in
            guard let d = data,
                  let decoded = try? JSONDecoder().decode(KodaCloudResponse.self, from: d),
                  let st = decoded.state,
                  st.hasRealData else {
                completion(nil)
                return
            }
            saveWidgetLocalCopy(st)
            completion(st)
        }.resume()
    }

    private static func widgetCacheDir() -> URL? {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first
    }

    private static func downscaleJpeg(from rawData: Data) -> (UIImage, Data)? {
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
        guard let jpeg = resized.jpegData(compressionQuality: 0.84) else { return (resized, rawData) }
        return (resized, jpeg)
    }

    static func loadCachedImage(fileName: String, urlStr: String?) -> UIImage? {
        if let u = urlStr, !u.isEmpty, let cacheDir = widgetCacheDir() {
            let urlFile = cacheDir.appendingPathComponent("cov_\(sha256Hex(u).prefix(20)).jpg")
            if let data = try? Data(contentsOf: urlFile), let img = UIImage(data: data) {
                return img
            }
        }
        if !fileName.isEmpty {
            for gid in candidateAppGroups() {
                if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                    let fileURL = dir.appendingPathComponent(fileName)
                    if let data = try? Data(contentsOf: fileURL), let img = UIImage(data: data) {
                        return img
                    }
                }
                if let ud = UserDefaults(suiteName: gid),
                   let data = ud.data(forKey: "koda_img_\(fileName)"),
                   let img = UIImage(data: data) {
                    return img
                }
            }
        }
        return nil
    }

    static func resolveImages(for state: KodaSharedState, allowNetwork: Bool, completion: @escaping (UIImage?, [Int: UIImage]) -> Void) {
        var curImg = loadCachedImage(fileName: "cover_current.jpg", urlStr: state.coverUrl)
        var recImgs: [Int: UIImage] = [:]
        var jobs: [(Int, String)] = [] // -1 = currentCover, 0..3 = recent

        if curImg == nil, let u = state.coverUrl, u.hasPrefix("http") {
            jobs.append((-1, u))
        }
        for (idx, item) in state.recent.prefix(4).enumerated() {
            if let img = loadCachedImage(fileName: item.coverFile, urlStr: item.coverUrl) {
                recImgs[idx] = img
            } else if let u = item.coverUrl, u.hasPrefix("http") {
                jobs.append((idx, u))
            }
        }

        if !allowNetwork || jobs.isEmpty {
            completion(curImg, recImgs)
            return
        }

        let lock = NSLock()
        let group = DispatchGroup()
        let cacheDir = widgetCacheDir()

        for (slot, uStr) in jobs {
            guard let url = URL(string: uStr) else { continue }
            group.enter()
            var req = URLRequest(url: url, cachePolicy: .returnCacheDataElseLoad, timeoutInterval: 4.0)
            req.httpMethod = "GET"
            URLSession.shared.dataTask(with: req) { data, _, _ in
                if let d = data, d.count > 400, let (img, jpeg) = downscaleJpeg(from: d) {
                    if let dir = cacheDir {
                        let out = dir.appendingPathComponent("cov_\(sha256Hex(uStr).prefix(20)).jpg")
                        try? jpeg.write(to: out, options: .atomic)
                    }
                    lock.lock()
                    if slot == -1 { curImg = img } else { recImgs[slot] = img }
                    lock.unlock()
                }
                group.leave()
            }.resume()
        }

        group.notify(queue: .main) {
            completion(curImg, recImgs)
        }
    }
}

struct KodaEntry: TimelineEntry {
    let date: Date
    let state: KodaSharedState
    let currentCover: UIImage?
    let recentCovers: [Int: UIImage]
}

struct KodaProvider: TimelineProvider {
    func placeholder(in context: Context) -> KodaEntry {
        KodaEntry(date: Date(), state: .placeholder, currentCover: nil, recentCovers: [:])
    }

    func getSnapshot(in context: Context, completion: @escaping (KodaEntry) -> Void) {
        if let local = KodaSharedStore.loadLocalSharedState() ?? KodaSharedStore.loadWidgetLocalCopy() {
            KodaSharedStore.resolveImages(for: local, allowNetwork: !context.isPreview) { cur, recs in
                completion(KodaEntry(date: Date(), state: local, currentCover: cur, recentCovers: recs))
            }
            return
        }
        if context.isPreview {
            completion(KodaEntry(date: Date(), state: .placeholder, currentCover: nil, recentCovers: [:]))
            return
        }
        KodaSharedStore.fetchCloudState(timeout: 2.5) { cloudState in
            let st = cloudState ?? .placeholder
            KodaSharedStore.resolveImages(for: st, allowNetwork: true) { cur, recs in
                completion(KodaEntry(date: Date(), state: st, currentCover: cur, recentCovers: recs))
            }
        }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<KodaEntry>) -> Void) {
        let finishWithState: (KodaSharedState) -> Void = { st in
            KodaSharedStore.resolveImages(for: st, allowNetwork: true) { cur, recs in
                let entry = KodaEntry(date: Date(), state: st, currentCover: cur, recentCovers: recs)
                let next = Calendar.current.date(byAdding: .minute, value: 15, to: Date()) ?? Date().addingTimeInterval(900)
                completion(Timeline(entries: [entry], policy: .after(next)))
            }
        }

        if let local = KodaSharedStore.loadLocalSharedState() {
            KodaSharedStore.saveWidgetLocalCopy(local)
            finishWithState(local)
            return
        }

        // App Group + Keychain unavailable (ESign wildcard cert) -> fetch directly from KODA Cloud API!
        KodaSharedStore.fetchCloudState(timeout: 4.5) { cloudState in
            if let st = cloudState {
                finishWithState(st)
            } else if let fallback = KodaSharedStore.loadWidgetLocalCopy() {
                finishWithState(fallback)
            } else {
                finishWithState(.placeholder)
            }
        }
    }
}

extension Image {
    @ViewBuilder
    func kodaFullColorCover() -> some View {
        #if compiler(>=6.0)
        if #available(iOS 18.0, *) {
            self.widgetAccentedRenderingMode(.fullColor)
        } else {
            self
        }
        #else
        self
        #endif
    }
}

struct KodaEmblemView: View {
    var size: CGFloat = 17

    var body: some View {
        ZStack(alignment: .topTrailing) {
            Text("K")
                .font(.system(size: size, weight: .black, design: .rounded))
                .foregroundColor(.white)
            Circle()
                .fill(Color(red: 0.784, green: 1.0, blue: 0.18))
                .frame(width: size * 0.28, height: size * 0.28)
                .offset(x: size * 0.16, y: size * 0.04)
        }
    }
}

extension View {
    @ViewBuilder
    func kodaWidgetCardBackground() -> some View {
        let bg = LinearGradient(
            gradient: Gradient(colors: [
                Color(red: 0.11, green: 0.115, blue: 0.13),
                Color(red: 0.055, green: 0.055, blue: 0.065)
            ]),
            startPoint: .topLeading,
            endPoint: .bottomTrailing
        )
        if #available(iOS 17.0, *) {
            self.containerBackground(bg, for: .widget)
        } else {
            self.padding(14).background(bg)
        }
    }
}

// 1. WIDGET: "Моя волна" (Small 2x2)
struct KodaWaveWidgetView: View {
    var entry: KodaEntry

    var body: some View {
        ZStack {
            VStack {
                HStack {
                    Spacer()
                    KodaEmblemView(size: 16)
                }
                Spacer()
            }
            HStack(spacing: 7) {
                Image(systemName: "play.fill")
                    .font(.system(size: 13, weight: .bold))
                    .foregroundColor(Color(red: 0.784, green: 1.0, blue: 0.18))
                Text("Моя волна")
                    .font(.system(size: 15, weight: .bold))
                    .foregroundColor(.white)
                    .lineLimit(1)
            }
        }
        .kodaWidgetCardBackground()
        .widgetURL(URL(string: "koda://shortcut/wave"))
    }
}

struct KodaWaveWidget: Widget {
    let kind: String = "KodaWaveWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: KodaProvider()) { entry in
            KodaWaveWidgetView(entry: entry)
        }
        .configurationDisplayName("Моя волна")
        .description("Включайте персональные рекомендации одним касанием")
        .supportedFamilies([.systemSmall])
    }
}

// 2. WIDGET: "Продолжить слушать" (Small 2x2 — full-color artwork even in iOS Liquid Glass / Tinted mode!)
struct KodaContinueWidgetView: View {
    var entry: KodaEntry

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top) {
                if let img = entry.currentCover {
                    Image(uiImage: img)
                        .resizable()
                        .kodaFullColorCover()
                        .aspectRatio(contentMode: .fill)
                        .frame(width: 78, height: 78)
                        .clipShape(RoundedRectangle(cornerRadius: 15, style: .continuous))
                } else {
                    ZStack {
                        RoundedRectangle(cornerRadius: 15, style: .continuous)
                            .fill(Color.white.opacity(0.08))
                        Image(systemName: "music.note")
                            .font(.system(size: 26, weight: .semibold))
                            .foregroundColor(Color.white.opacity(0.55))
                    }
                    .frame(width: 78, height: 78)
                }
                Spacer()
                KodaEmblemView(size: 16)
            }
            Spacer(minLength: 0)
            VStack(alignment: .leading, spacing: 2) {
                Text(entry.state.title.isEmpty ? "Моя волна" : entry.state.title)
                    .font(.system(size: 14.5, weight: .bold))
                    .foregroundColor(.white)
                    .lineLimit(1)
                Text(entry.state.artist.isEmpty ? "KODA Music" : entry.state.artist)
                    .font(.system(size: 12.5, weight: .medium))
                    .foregroundColor(Color.white.opacity(0.62))
                    .lineLimit(1)
            }
        }
        .kodaWidgetCardBackground()
        .widgetURL(URL(string: "koda://shortcut/resume"))
    }
}

struct KodaContinueWidget: Widget {
    let kind: String = "KodaContinueWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: KodaProvider()) { entry in
            KodaContinueWidgetView(entry: entry)
        }
        .configurationDisplayName("Продолжить слушать")
        .description("Включайте трек, на котором остановились")
        .supportedFamilies([.systemSmall])
    }
}

// 3. WIDGET: "Недавно играло" (Medium 4x2 — 4 full-color square album covers!)
struct KodaRecentWidgetView: View {
    var entry: KodaEntry

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Вы недавно слушали")
                    .font(.system(size: 14.5, weight: .semibold))
                    .foregroundColor(.white)
                Spacer()
                KodaEmblemView(size: 16)
            }
            HStack(spacing: 10) {
                ForEach(0..<4, id: \.self) { idx in
                    let hasItem = idx < entry.state.recent.count
                    let cover = entry.recentCovers[idx]
                    let dest = URL(string: hasItem ? "koda://shortcut/recent_\(idx)" : (idx == 3 ? "koda://shortcut/likes" : "koda://shortcut/wave"))!
                    Link(destination: dest) {
                        if let img = cover {
                            Image(uiImage: img)
                                .resizable()
                                .kodaFullColorCover()
                                .aspectRatio(contentMode: .fill)
                                .frame(maxWidth: .infinity)
                                .aspectRatio(1, contentMode: .fit)
                                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                        } else if idx == 3 && !hasItem {
                            ZStack {
                                RoundedRectangle(cornerRadius: 14, style: .continuous)
                                    .fill(Color.white.opacity(0.10))
                                Image(systemName: "heart.fill")
                                    .font(.system(size: 22, weight: .bold))
                                    .foregroundColor(Color(red: 0.784, green: 1.0, blue: 0.18))
                            }
                            .frame(maxWidth: .infinity)
                            .aspectRatio(1, contentMode: .fit)
                        } else {
                            ZStack {
                                RoundedRectangle(cornerRadius: 14, style: .continuous)
                                    .fill(Color.white.opacity(0.08))
                                Image(systemName: hasItem ? "music.note" : "waveform")
                                    .font(.system(size: 18, weight: .semibold))
                                    .foregroundColor(Color.white.opacity(0.5))
                            }
                            .frame(maxWidth: .infinity)
                            .aspectRatio(1, contentMode: .fit)
                        }
                    }
                }
            }
        }
        .kodaWidgetCardBackground()
        .widgetURL(URL(string: "koda://shortcut/recent"))
    }
}

struct KodaRecentWidget: Widget {
    let kind: String = "KodaRecentWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: KodaProvider()) { entry in
            KodaRecentWidgetView(entry: entry)
        }
        .configurationDisplayName("Недавно играло")
        .description("Выбирайте и включайте то, что недавно слушали")
        .supportedFamilies([.systemMedium])
    }
}

@main
struct KodaWidgetsBundle: WidgetBundle {
    var body: some Widget {
        KodaWaveWidget()
        KodaContinueWidget()
        KodaRecentWidget()
    }
}
