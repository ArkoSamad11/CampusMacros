//
//  APIConfig.swift
//  Points the app at the Flask server. Set useMockData to preview screens offline.
//
import Foundation

enum APIConfig {
    /// true  -> MockMenuService (no backend needed)
    /// false -> Backend.shared (http://127.0.0.1:8000 from the iOS Simulator)
    static let useMockData = false

    static let baseURL = URL(string: "http://localhost:8000")!
}

enum Services {
    static let menu: any MenuService = APIConfig.useMockData
        ? MockMenuService()
        : Backend.shared
}
