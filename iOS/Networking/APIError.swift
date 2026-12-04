//
//  APIError.swift
//  Failures from the CampusMacros API, including the message the server sent.
//
import Foundation

enum APIError: LocalizedError {
    case invalidURL
    case notLoggedIn
    case badStatus(Int, String)
    case decoding(Error)

    var statusCode: Int? {
        if case .badStatus(let code, _) = self { return code }
        return nil
    }

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "The server address is invalid."
        case .notLoggedIn:
            return "Log in on the Profile tab to continue."
        case .badStatus(_, let message):
            return message
        case .decoding(let error):
            return "We couldn't read the server's response. \(error)"
        }
    }
}
