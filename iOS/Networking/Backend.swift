//
//  Backend.swift
//  The live CampusMacros API: halls, menus, login, chat, and meal plans.
//
import Foundation
import Observation

@Observable
@MainActor
final class Backend: MenuService {
    static let shared = Backend(baseURL: APIConfig.baseURL)

    let baseURL: URL
    private(set) var session: UserSession?

    private let urlSession: URLSession
    private var refreshTask: Task<Void, Error>?
    private let encoder: JSONEncoder
    private let decoder: JSONDecoder

    init(baseURL: URL, urlSession: URLSession = .shared) {
        self.baseURL = baseURL
        self.urlSession = urlSession
        self.session = SessionStore.load()

        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        self.encoder = encoder

        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        self.decoder = decoder
    }

    // MARK: - Menus

    func fetchHalls() async throws -> [DiningHall] {
        try await get("api/halls/")
    }

    func fetchMenu(hallID: Int, meal: MealPeriod) async throws -> [Dish] {
        // The first load of a menu estimates nutrition, so it can take longer than a hall list.
        let response: MenuResponse = try await get(
            "api/halls/\(hallID)/menu/",
            query: [URLQueryItem(name: "meal", value: meal.rawValue)],
            timeout: 180
        )
        return response.dishes
    }

    // MARK: - Account

    func register(username: String, password: String) async throws {
        try await authenticate("api/register/", username: username, password: password)
    }

    func login(username: String, password: String) async throws {
        try await authenticate("api/login/", username: username, password: password)
    }

    func logout() async {
        if session != nil {
            let _: MessageBody? = try? await post("api/logout/", authorize: true)
        }
        session = nil
        SessionStore.clear()
    }

    // MARK: - Nutrition

    /// Asks the server to look up a menu dish's nutrition, which it saves for next time.
    func lookUpNutrition(for dish: Dish) async throws -> Dish {
        let food: FoodLookup = try await post("api/foods/\(dish.id)/nutrition/", authorize: false)
        return Dish(
            id: dish.id,
            name: dish.name,
            station: dish.station,
            servingDescription: food.servingDescription,
            macros: food.macros,
            source: food.source,
            sourceName: food.sourceName
        )
    }

    // MARK: - Chat and meal plans

    func chat(message: String) async throws -> ChatResult {
        try await post("api/chat/", body: ChatBody(message: message, history: []), authorize: true, timeout: 180)
    }

    func mealPlans() async throws -> [SavedMealPlan] {
        try await get("api/meal-plans/", authorize: true, timeout: 180)
    }

    func createMealPlan(name: String, date: String, items: [MealPlanItemDraft]) async throws -> SavedMealPlan {
        let draft = MealPlanDraft(name: name, date: date, items: items)
        return try await post("api/meal-plans/", body: draft, authorize: true, timeout: 180)
    }

    func deleteMealPlan(id: Int) async throws -> SavedMealPlan {
        try await send(method: "DELETE", path: "api/meal-plans/\(id)/", authorize: true)
    }

    // MARK: - Requests

    private func authenticate(_ path: String, username: String, password: String) async throws {
        let response: AuthResponse = try await post(path, body: AuthRequest(username: username, password: password))
        let stored = UserSession(
            userId: response.user.id,
            username: response.user.username,
            sessionToken: response.sessionToken,
            refreshToken: response.refreshToken,
            sessionExpiration: response.sessionExpiration
        )
        session = stored
        SessionStore.save(stored)
    }

    private func get<T: Decodable>(
        _ path: String,
        query: [URLQueryItem] = [],
        authorize: Bool = false,
        timeout: TimeInterval = 60
    ) async throws -> T {
        try await send(method: "GET", path: path, query: query, authorize: authorize, timeout: timeout)
    }

    private func post<T: Decodable>(_ path: String, authorize: Bool) async throws -> T {
        try await send(method: "POST", path: path, authorize: authorize)
    }

    private func post<T: Decodable, Body: Encodable>(
        _ path: String,
        body: Body,
        authorize: Bool = false,
        timeout: TimeInterval = 60
    ) async throws -> T {
        try await send(method: "POST", path: path, body: try encoder.encode(body), authorize: authorize, timeout: timeout)
    }

    private func send<T: Decodable>(
        method: String,
        path: String,
        query: [URLQueryItem] = [],
        body: Data? = nil,
        authorize: Bool = false,
        allowRefresh: Bool = true,
        timeout: TimeInterval = 60
    ) async throws -> T {
        let tokenUsed = authorize ? session?.sessionToken : nil
        if authorize, tokenUsed == nil { throw APIError.notLoggedIn }

        var request = URLRequest(url: try makeURL(path: path, query: query))
        request.httpMethod = method
        request.timeoutInterval = timeout
        request.cachePolicy = .reloadIgnoringLocalCacheData
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = body
        }
        if let tokenUsed {
            request.setValue("Bearer \(tokenUsed)", forHTTPHeaderField: "Authorization")
        }

        let (data, response) = try await urlSession.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.badStatus(-1, "The server returned an error.")
        }

        if http.statusCode == 401, authorize, allowRefresh {
            if session?.sessionToken != tokenUsed {
                return try await send(
                    method: method, path: path, query: query, body: body,
                    authorize: true, allowRefresh: false, timeout: timeout
                )
            }
            try await refreshSession()
            return try await send(
                method: method, path: path, query: query, body: body,
                authorize: true, allowRefresh: false, timeout: timeout
            )
        }

        guard (200..<300).contains(http.statusCode) else {
            let message = (try? decoder.decode(ErrorBody.self, from: data))?.error
                ?? "The server returned an error (code \(http.statusCode))."
            throw APIError.badStatus(http.statusCode, message)
        }

        do {
            return try decoder.decode(T.self, from: data)
        } catch {
            throw APIError.decoding(error)
        }
    }

    /// Trades the refresh token for a new session. Parallel 401s share one refresh.
    private func refreshSession() async throws {
        if let refreshTask {
            try await refreshTask.value
            return
        }
        let task = Task { try await self.performRefresh() }
        refreshTask = task
        defer { refreshTask = nil }
        do {
            try await task.value
        } catch {
            if let api = error as? APIError, api.statusCode == 401 {
                session = nil
                SessionStore.clear()
            }
            throw error
        }
    }

    private func performRefresh() async throws {
        guard let refreshToken = session?.refreshToken else { throw APIError.notLoggedIn }
        var request = URLRequest(url: try makeURL(path: "api/session/"))
        request.httpMethod = "POST"
        request.timeoutInterval = 60
        request.setValue("Bearer \(refreshToken)", forHTTPHeaderField: "Authorization")

        let (data, response) = try await urlSession.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.badStatus(-1, "The server returned an error.")
        }
        guard (200..<300).contains(http.statusCode) else {
            let message = (try? decoder.decode(ErrorBody.self, from: data))?.error ?? "Please log in again."
            throw APIError.badStatus(http.statusCode, message)
        }

        let tokens = try decoder.decode(TokenRefresh.self, from: data)
        guard var current = session else { throw APIError.notLoggedIn }
        current.sessionToken = tokens.sessionToken
        current.refreshToken = tokens.refreshToken
        current.sessionExpiration = tokens.sessionExpiration
        session = current
        SessionStore.save(current)
    }

    private func makeURL(path: String, query: [URLQueryItem] = []) throws -> URL {
        let root = baseURL.absoluteString.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let relative = path.hasPrefix("/") ? String(path.dropFirst()) : path
        guard var components = URLComponents(string: root + "/" + relative) else { throw APIError.invalidURL }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw APIError.invalidURL }
        return url
    }
}

private struct AuthRequest: Encodable {
    let username: String
    let password: String
}

private struct AuthResponse: Decodable {
    struct User: Decodable {
        let id: Int
        let username: String
    }

    let user: User
    let sessionToken: String
    let sessionExpiration: Int
    let refreshToken: String
}

private struct TokenRefresh: Decodable {
    let sessionToken: String
    let sessionExpiration: Int
    let refreshToken: String
}

private struct FoodLookup: Decodable {
    let servingDescription: String?
    let macros: Macros?
    let source: NutritionSource?
    let sourceName: String?
}

private struct ChatBody: Encodable {
    let message: String
    let history: [ChatTurn]
}

private struct ChatTurn: Encodable {
    let role: String
    let content: String
}

private struct MessageBody: Decodable {
    let message: String
}

private struct ErrorBody: Decodable {
    let error: String
}
