import WidgetKit
import SwiftUI
import UIKit

struct KodaRecentTrack: Codable {
    let title: String
    let artist: String
    let coverFile: String
}

struct KodaSharedState: Codable {
    let title: String
    let artist: String
    let playing: Bool
    let recent: [KodaRecentTrack]

    static let placeholder = KodaSharedState(
        title: "Моя волна",
        artist: "KODA Music",
        playing: false,
        recent: []
    )
}

enum KodaSharedStore {
    private static func embeddedAppGroups() -> [String] {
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

    private static func candidateGroupIDs() -> [String] {
        var ids: [String] = []
        for g in embeddedAppGroups() where !g.isEmpty && !ids.contains(g) {
            ids.append(g)
        }
        if let bid = Bundle.main.bundleIdentifier {
            let parts = bid.split(separator: ".")
            if parts.count > 2 {
                let hostBid = parts.dropLast().joined(separator: ".")
                let derived = "group.\(hostBid)"
                if !ids.contains(derived) { ids.append(derived) }
            }
        }
        if !ids.contains("group.com.koda.music") {
            ids.append("group.com.koda.music")
        }
        return ids
    }

    static func containerURL() -> URL? {
        for gid in candidateGroupIDs() {
            if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                return dir
            }
        }
        return nil
    }

    static func loadState() -> KodaSharedState {
        for gid in candidateGroupIDs() {
            if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                let fileURL = dir.appendingPathComponent("widget_state.json")
                if let data = try? Data(contentsOf: fileURL),
                   let decoded = try? JSONDecoder().decode(KodaSharedState.self, from: data) {
                    return decoded
                }
            }
            if let ud = UserDefaults(suiteName: gid),
               let data = ud.data(forKey: "koda_widget_state"),
               let decoded = try? JSONDecoder().decode(KodaSharedState.self, from: data) {
                return decoded
            }
        }
        return .placeholder
    }

    static func loadImage(named name: String) -> UIImage? {
        guard !name.isEmpty else { return nil }
        for gid in candidateGroupIDs() {
            if let dir = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: gid) {
                let fileURL = dir.appendingPathComponent(name)
                if let data = try? Data(contentsOf: fileURL), let img = UIImage(data: data) {
                    return img
                }
            }
            if let ud = UserDefaults(suiteName: gid),
               let data = ud.data(forKey: "koda_img_\(name)"),
               let img = UIImage(data: data) {
                return img
            }
        }
        return nil
    }
}

struct KodaEntry: TimelineEntry {
    let date: Date
    let state: KodaSharedState
}

struct KodaProvider: TimelineProvider {
    func placeholder(in context: Context) -> KodaEntry {
        KodaEntry(date: Date(), state: .placeholder)
    }

    func getSnapshot(in context: Context, completion: @escaping (KodaEntry) -> Void) {
        completion(KodaEntry(date: Date(), state: KodaSharedStore.loadState()))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<KodaEntry>) -> Void) {
        let entry = KodaEntry(date: Date(), state: KodaSharedStore.loadState())
        let next = Calendar.current.date(byAdding: .minute, value: 20, to: Date()) ?? Date().addingTimeInterval(1200)
        completion(Timeline(entries: [entry], policy: .after(next)))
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
        let cover = KodaSharedStore.loadImage(named: "cover_current.jpg")
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top) {
                if let img = cover {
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
                    let cover = hasItem ? KodaSharedStore.loadImage(named: entry.state.recent[idx].coverFile) : nil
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
