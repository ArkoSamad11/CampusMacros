//
//  APIConfig.swift
//  Points the app at the Flask server. Set useMockData to preview screens offline.
//
import Foundation

enum APIConfig {
    /// true  -> MockMenuService (no backend needed)
    /// false -> Backend.shared
    static let useMockData = false

    /// The server address, checked in this order:
    /// 1. A launch argument, e.g. `-APIBaseURL http://192.168.1.20:8000` in the scheme's Run settings.
    /// 2. `APIBaseURL` in Info.plist, which comes from `API_BASE_URL` in Config/Local.xcconfig or Config/Base.xcconfig.
    /// 3. http://localhost:8000, which only the iOS Simulator can reach.
    static let baseURL: URL = {
        let candidates = [
            UserDefaults.standard.string(forKey: "APIBaseURL"),
            Bundle.main.object(forInfoDictionaryKey: "APIBaseURL") as? String,
        ]
        for case let text? in candidates {
            let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if let url = URL(string: trimmed), url.scheme != nil, url.host != nil {
                return url
            }
        }
        return URL(string: "http://localhost:8000")!
    }()
}

@MainActor
enum Services {
    static let menu: any MenuService = APIConfig.useMockData
        ? MockMenuService()
        : Backend.shared
}
