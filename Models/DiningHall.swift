//
//  DiningHall.swift
//  A dining hall plus the meal periods it serves.
//
import Foundation

struct DiningHall: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let campusArea: String
    let location: String
    let openNow: Bool
    let hoursSummary: String
}

enum MealPeriod: String, Codable, CaseIterable, Identifiable {
    case breakfast, lunch, dinner

    var id: String { rawValue }
    var displayName: String { rawValue.capitalized }

    /// Breakfast before 11:00, lunch before 16:00, otherwise dinner. Ithaca time, matching the API.
    static var current: MealPeriod {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "America/New_York") ?? .current
        let hour = calendar.component(.hour, from: .now)
        switch hour {
        case ..<11: return .breakfast
        case 11..<16: return .lunch
        default: return .dinner
        }
    }

    /// How many meals are left today, counting this one. Used to split the day's remaining macros.
    var mealsLeftToday: Int {
        switch self {
        case .breakfast: return 3
        case .lunch: return 2
        case .dinner: return 1
        }
    }
}

/// Shape of GET /api/halls/{id}/menu/
struct MenuResponse: Codable {
    let hallId: Int
    let date: String
    let meal: MealPeriod
    let dishes: [Dish]
}
