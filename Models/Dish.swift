//
//  Dish.swift
//  One menu item. Nutrition is missing until the backend has looked the food up.
//
import Foundation

/// Where the nutrition numbers came from.
enum NutritionSource: String, Codable, Hashable {
    case usda
    case ai

    /// Unknown values from the server should not fail the whole menu decode.
    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = NutritionSource(rawValue: raw) ?? .ai
    }
}

struct Dish: Codable, Identifiable, Hashable {
    /// Food id from the API. Meal plans save this value.
    let id: Int
    let name: String
    let station: String
    let servingDescription: String?
    let macros: Macros?
    let source: NutritionSource?
    let sourceName: String?

    /// The same food can appear at more than one station. Lists use this so each row stays unique.
    var rowID: String { "\(id)|\(station)|\(name)" }
}
