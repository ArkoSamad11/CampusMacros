//
//  Recommender.swift
//  Ranks dishes that already have nutrition against the calories still left today.
//
import Foundation

enum Recommender {
    /// How many dishes Home shows.
    static let maxResults = 10

    /// Toppings, condiments, and menu headings aren't meals, so they're never recommended.
    /// These are the same word lists the backend's meal planner uses (Backend/src/planner.py).
    private static let skipWords: Set<String> = [
        "grated", "shredded", "crumbled", "diced", "assorted", "station", "service", "bar",
    ]
    private static let condimentLastWords: Set<String> = [
        "dressing", "vinaigrette", "sauce", "gravy", "salsa", "relish", "ketchup", "mustard", "mayonnaise",
        "syrup", "honey", "jam", "jelly", "butter", "topping", "toppings", "croutons", "sprinkles",
        "seasoning", "pickles", "onion", "onions", "scallions", "garnish", "condiments",
    ]

    /// Highest-scoring dishes first. Dishes without nutrition, tiny items, and condiments are left out.
    static func rank(_ dishes: [Dish], remaining: Macros) -> [Dish] {
        let meals = dishes.filter { dish in
            guard let macros = dish.macros else { return false }
            return macros.calories >= 30 && !isCondiment(dish.name)
        }
        let ranked = meals.sorted { score($0, remaining: remaining) > score($1, remaining: remaining) }
        return Array(ranked.prefix(maxResults))
    }

    /// True for names like "House Dressing" (last word) or "Grated Parmesan Cheese" (any word).
    static func isCondiment(_ name: String) -> Bool {
        let words = name.lowercased()
            .split { !$0.isLetter && !$0.isNumber }
            .map(String.init)
        guard let lastWord = words.last else { return true }
        return !skipWords.isDisjoint(with: words) || condimentLastWords.contains(lastWord)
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
