//
//  UserSession.swift
//  The logged-in user and the tokens the API expects on later requests.
//
import Foundation

struct UserSession: Codable, Equatable {
    var userId: Int
    var username: String
    var sessionToken: String
    var refreshToken: String
    var sessionExpiration: Int
}
