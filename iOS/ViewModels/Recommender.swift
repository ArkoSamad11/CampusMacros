//
//  Recommender.swift
//  Ranks dishes that already have nutrition against the calories still left today.
//
import Foundation

enum Recommender {
    static let maxResults = 10

    /// Same word lists as Backend/src/planner.py, so condiments and toppings aren't recommended.
    private static let skipWords: [String] = [
        "grated", "shredded", "crumbled", "diced", "assorted", "station", "service", "bar", "choice", "own",
    ]
    private static let condimentLastWords: [String] = [
        "dressing", "vinaigrette", "sauce", "gravy", "salsa", "relish", "ketchup", "mustard", "mayonnaise",
        "syrup", "honey", "jam", "jelly", "butter", "topping", "toppings", "croutons", "sprinkles",
        "seasoning", "pickles", "onion", "onions", "scallions", "garnish", "condiments", "marinade", "brine",
        "chutney", "pesto", "beverage", "beverages",
    ]

    /// Highest-scoring dishes first. Dishes without nutrition, tiny items, and condiments are left out.
    static func rank(_ dishes: [Dish], remaining: Macros) -> [Dish] {
        var meals: [Dish] = []
        for dish in dishes {
            if let macros = dish.macros, macros.calories >= 30, !isCondiment(dish.name) {
                meals.append(dish)
            }
        }
        let ranked = meals.sorted { score($0, remaining: remaining) > score($1, remaining: remaining) }
        return Array(ranked.prefix(maxResults))
    }

    /// True for names like "House Dressing" (last word) or "Grated Parmesan Cheese" (any word).
    static func isCondiment(_ name: String) -> Bool {
        let words = name.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted)
        var nonEmptyWords: [String] = []
        for word in words {
            if !word.isEmpty {
                nonEmptyWords.append(word)
            }
        }

        guard let lastWord = nonEmptyWords.last else {
            return true
        }
        for word in nonEmptyWords {
            if skipWords.contains(word) {
                return true
            }
        }
        return condimentLastWords.contains(lastWord)
    }

    /// Higher = better fit. Rewards protein per calorie, penalizes blowing the calorie budget.
    static func score(_ dish: Dish, remaining: Macros) -> Double {
        guard let macros = dish.macros else { return -.infinity }
        let proteinPerCalorie = macros.protein / max(macros.calories, 1)
        let caloriesOver = max(macros.calories - remaining.calories, 0)
        return proteinPerCalorie * 100 - caloriesOver / 50
    }

    /// Short explanation shown on a dish card.
    static func reason(for dish: Dish, remaining: Macros, hideCalories: Bool) -> String {
        guard let macros = dish.macros else { return "Nutrition not available yet" }
        return reason(for: macros, remaining: remaining, hideCalories: hideCalories)
    }

    static func reason(for macros: Macros, remaining: Macros, hideCalories: Bool) -> String {
        let protein = "\(macros.protein.rounded0) g protein"
        if hideCalories {
            return protein
        }
        if macros.calories <= remaining.calories {
            return "\(protein) · Fits remaining calorie budget"
        }
        return "\(protein) · Over remaining calorie budget"
    }
}
