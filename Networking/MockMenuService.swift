//
//  MockMenuService.swift
//  Offline stand-in for the menu endpoints. Numbers here are not real dining data.
//
import Foundation

struct MockMenuService: MenuService {
    var latency: Duration = .milliseconds(600)

    func fetchHalls() async throws -> [DiningHall] {
        try await Task.sleep(for: latency)
        return MockData.halls
    }

    func fetchMenu(hallID: Int, meal: MealPeriod) async throws -> [Dish] {
        try await Task.sleep(for: latency)
        return meal == .breakfast ? MockData.breakfastDishes : MockData.mainDishes
    }
}

enum MockData {
    static let halls: [DiningHall] = [
        DiningHall(id: 1, name: "Morrison", campusArea: "north", location: "North Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 2, name: "Appel", campusArea: "north", location: "North Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 3, name: "Risley Dining Room", campusArea: "north", location: "North Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 4, name: "Okenshields", campusArea: "central", location: "Central Campus", openNow: true, hoursSummary: "11:00 AM - 2:00 PM"),
        DiningHall(id: 5, name: "Becker House", campusArea: "west", location: "West Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 6, name: "Bethe House", campusArea: "west", location: "West Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 7, name: "Cook House", campusArea: "west", location: "West Campus", openNow: false, hoursSummary: "5:00 PM - 8:00 PM"),
        DiningHall(id: 8, name: "Keeton House", campusArea: "west", location: "West Campus", openNow: true, hoursSummary: "11:00 AM - 8:00 PM"),
        DiningHall(id: 9, name: "Rose House", campusArea: "west", location: "West Campus", openNow: false, hoursSummary: "5:00 PM - 8:00 PM"),
    ]

    static let mainDishes: [Dish] = [
        dish(101, "Grilled Chicken Breast", "Grill", "1 piece (~5 oz)", Macros(calories: 280, protein: 42, carbs: 0, fat: 11), .usda),
        dish(102, "Beef Chili", "Soup", "1 ladle (~8 oz)", Macros(calories: 320, protein: 24, carbs: 28, fat: 12), .ai),
        dish(103, "Cheese Pizza", "Pizza", "1 slice", Macros(calories: 300, protein: 12, carbs: 36, fat: 12), .usda),
        dish(104, "Tofu Vegetable Stir Fry", "Wok", "1 scoop (~6 oz)", Macros(calories: 260, protein: 16, carbs: 22, fat: 12), .ai),
        dish(105, "Brown Rice", "Sides", "1 scoop (~1 cup)", Macros(calories: 215, protein: 5, carbs: 45, fat: 2), .usda),
        dish(106, "Caesar Salad", "Salad Bar", "1 bowl", Macros(calories: 180, protein: 6, carbs: 9, fat: 14), .ai),
        dish(107, "Roasted Broccoli", "Sides", "1 scoop (~1/2 cup)", Macros(calories: 90, protein: 4, carbs: 10, fat: 4), .usda),
    ]

    static let breakfastDishes: [Dish] = [
        dish(201, "Scrambled Eggs", "Hot Line", "1 scoop (~2 eggs)", Macros(calories: 200, protein: 14, carbs: 2, fat: 15), .usda),
        dish(202, "Oatmeal", "Hot Line", "1 bowl", Macros(calories: 150, protein: 5, carbs: 27, fat: 3), .usda),
        dish(203, "Greek Yogurt Parfait", "Cold Bar", "1 cup", Macros(calories: 220, protein: 15, carbs: 30, fat: 5), .ai),
        dish(204, "Blueberry Pancakes", "Griddle", "2 pancakes", Macros(calories: 350, protein: 8, carbs: 60, fat: 9), .ai),
    ]

    private static func dish(
        _ id: Int, _ name: String, _ station: String, _ serving: String, _ macros: Macros, _ source: NutritionSource
    ) -> Dish {
        Dish(id: id, name: name, station: station, servingDescription: serving, macros: macros, source: source, sourceName: nil)
    }
}
