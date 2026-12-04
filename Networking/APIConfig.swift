//
//  APIConfig.swift
//  Points the app at the Flask server. Set useMockData to preview screens offline.
//
import Foundation

enum APIConfig {
    /// true  -> MockMenuService (no backend needed)
    /// false -> Backend.shared
    static let useMockData = false

    /// The server the app talks to
    static let baseURL = findBaseURL()

    /// Picks the server address, checking these in order:
    /// 1. A launch argument, like `-APIBaseURL http://192.168.1.20:8000` in the scheme's Run settings
    /// 2. `APIBaseURL` in Info.plist, which comes from `API_BASE_URL` in Config/Local.xcconfig or Config/Base.xcconfig
    /// 3. http://localhost:8000, which only the iOS Simulator can reach
    private static func findBaseURL() -> URL {
        // 1. Check for a launch argument
        if let text = UserDefaults.standard.string(forKey: "APIBaseURL") {
            if let url = makeURL(from: text) {
                return url
            }
        }

        // 2. Check Info.plist
        if let text = Bundle.main.object(forInfoDictionaryKey: "APIBaseURL") as? String {
            if let url = makeURL(from: text) {
                return url
            }
        }

        // 3. Fall back to localhost (this string is always a valid URL, so force unwrapping is safe)
        return URL(string: "http://localhost:8000")!
    }

    /// Turns text like "http://localhost:8000" into a URL, or returns nil if it isn't a full address
    private static func makeURL(from text: String) -> URL? {
        let trimmedText = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: trimmedText), url.scheme != nil, url.host != nil else {
            return nil
        }
        return url
    }
}

@MainActor
enum Services {
    static let menu: any MenuService = APIConfig.useMockData
        ? MockMenuService()
        : Backend.shared
}
