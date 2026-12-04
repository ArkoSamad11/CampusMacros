//
//  APIConfig.swift
//  Points the app at the Flask server. Set useMockData to preview screens offline.
//
import Foundation

enum APIConfig {
    /// true  -> MockMenuService (no backend needed)
    /// false -> Backend.shared
    static let useMockData = false

    static let baseURL = findBaseURL()

    /// Uses the -APIBaseURL launch argument, then APIBaseURL in Info.plist, then localhost.
    private static func findBaseURL() -> URL {
        if let text = UserDefaults.standard.string(forKey: "APIBaseURL"), let url = makeURL(from: text) {
            return url
        }
        if let text = Bundle.main.object(forInfoDictionaryKey: "APIBaseURL") as? String,
           let url = makeURL(from: text) {
            return url
        }
        return URL(string: "http://localhost:8000")!
    }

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
