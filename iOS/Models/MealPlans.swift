//
//  MealPlans.swift
//  JSON shapes for chat suggestions and saved meal plans.
//
import Foundation

struct PlannedFood: Decodable, Identifiable {
    let foodId: Int
    let name: String
    let servings: Double
    let servingDescription: String?
    let macros: Macros?

    var id: String { "\(foodId)|\(servings)|\(name)" }
}

struct SuggestedMeal: Decodable, Identifiable {
    let hall: String
    let meal: String
    let date: String
    let items: [PlannedFood]
    let totals: Macros

    var id: String {
        let foods = items.map { String($0.foodId) }.joined(separator: ",")
        return "\(hall)|\(meal)|\(date)|\(foods)"
    }
}

struct ChatResult: Decodable {
    let reply: String
    let mealPlans: [SuggestedMeal]
}

struct SavedMealPlan: Decodable, Identifiable {
    let id: Int
    let name: String
    let date: String
    let items: [PlannedFood]
    let totals: Macros
}

struct MealPlanDraft: Encodable {
    let name: String
    let date: String
    let items: [MealPlanItemDraft]
}

struct MealPlanItemDraft: Encodable {
    let foodId: Int
    let servings: Double
}
