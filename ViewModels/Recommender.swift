//
//  Recommender.swift
//  Ranks dishes that already have nutrition against the calories still left today.
//
import Foundation

enum Recommender {
    /// Highest-scoring dishes first. Dishes without nutrition are left out.
    static func rank(_ dishes: [Dish], remaining: Macros) -> [Dish] {
        dishes
            .filter { $0.macros != nil }
            .sorted { score($0, remaining: remaining) > score($1, remaining: remaining) }
    }

    /// Higher = better fit. Rewards protein per calorie, penalizes blowing the calorie budget.
    static func score(_ dish: Dish, remaining: Macros) -> Double {
        guard let macros = dish.macros else { return -.infinity }
        let proteinPerCalorie = macros.protein / max(macros.calories, 1)
        let caloriesOver = max(macros.calories - remaining.calories, 0)
        return proteinPerCalorie * 100 - caloriesOver / 50
    }

    /// Short explanation shown on the recommendation card.
    static func reason(for dish: Dish, remaining: Macros) -> String {
        guard let macros = dish.macros else { return "Nutrition not available yet" }
        let protein = macros.protein.rounded0
        if macros.calories <= remaining.calories {
            return "\(protein)g protein · fits your remaining calorie budget"
        } else {
            return "\(protein)g protein · a bit over your remaining calories"
        }
    }
}
