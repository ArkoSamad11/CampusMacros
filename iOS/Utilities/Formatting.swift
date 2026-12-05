//
//  Formatting.swift
//  Small helpers shared by several views.
//
import Foundation

/// Button and toast labels: 0.5 -> "0.5x", 1 -> "1x", 2 -> "2x".
func portionLabel(_ portion: Double) -> String {
    let whole = portion.rounded()
    if abs(portion - whole) < 0.001 {
        return "\(Int(whole))x"
    }
    return String(format: "%.1fx", locale: Locale(identifier: "en_US_POSIX"), portion)
}

/// Portion picker labels, always one decimal: "0.5x", "1.0x", "1.5x", "2.0x".
func portionOptionLabel(_ portion: Double) -> String {
    String(format: "%.1fx", locale: Locale(identifier: "en_US_POSIX"), portion)
}

/// Calories and macros still left today. Negative means the goal is already past.
func dailyRemaining(eaten: Macros, calories: Int, protein: Int, carbs: Int, fat: Int) -> Macros {
    Macros(
        calories: Double(calories) - eaten.calories,
        protein: Double(protein) - eaten.protein,
        carbs: Double(carbs) - eaten.carbs,
        fat: Double(fat) - eaten.fat
    )
}

/// One line of calories and macros, used where the chip row is too wide.
func macroSummary(_ macros: Macros, hideCalories: Bool) -> String {
    let parts = [
        "\(macros.protein.rounded0)g protein",
        "\(macros.carbs.rounded0)g carbs",
        "\(macros.fat.rounded0)g fat",
    ]
    if hideCalories {
        return parts.joined(separator: " · ")
    }
    return "\(macros.calories.rounded0) kcal · " + parts.joined(separator: " · ")
}

/// YYYY-MM-DD in Ithaca, which is the date the API uses for menus and meal plans.
func ithacaDateString(from date: Date = .now) -> String {
    let formatter = DateFormatter()
    formatter.calendar = Calendar(identifier: .gregorian)
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone(identifier: "America/New_York")
    formatter.dateFormat = "yyyy-MM-dd"
    return formatter.string(from: date)
}

extension Double {
    /// Rounds to a whole number for display: 41.6 -> "42"
    var rounded0: String { String(Int(self.rounded())) }
}

extension Error {
    /// True when a request was cancelled (e.g. user left the screen).
    /// We ignore these instead of showing an error message.
    var isCancellation: Bool {
        self is CancellationError || (self as? URLError)?.code == .cancelled
    }
}
