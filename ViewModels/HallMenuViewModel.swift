//
//  HallMenuViewModel.swift
//  Loads one hall's menu for the selected meal and sorts it.
//
import Foundation
import Observation

enum SortOption: String, CaseIterable, Identifiable {
    case protein = "Most protein"
    case calories = "Fewest calories"
    case name = "Name"

    var id: String { rawValue }
}

@Observable
@MainActor
final class HallMenuViewModel {
    let hall: DiningHall
    var selectedMeal: MealPeriod = .current
    var sortOption: SortOption = .protein
    private(set) var state: LoadState<[Dish]> = .idle

    private let service: any MenuService
    private var loadedMeal: MealPeriod?

    init(hall: DiningHall, service: (any MenuService)? = nil) {
        self.hall = hall
        self.service = service ?? Services.menu
    }

    func load(isRefresh: Bool = false) async {
        let meal = selectedMeal
        if !isRefresh, loadedMeal == meal, case .loaded = state { return }
        if !isRefresh { state = .loading }

        do {
            let dishes = try await service.fetchMenu(hallID: hall.id, meal: meal)
            state = .loaded(dishes)
            loadedMeal = meal
        } catch {
            if error.isCancellation { return }
            state = .failed(error.localizedDescription)
        }
    }

    /// Dishes that still have no nutrition sort after the ones that do.
    func visibleDishes(from dishes: [Dish]) -> [Dish] {
        switch sortOption {
        case .protein:
            return dishes.sorted { ($0.macros?.protein ?? -1) > ($1.macros?.protein ?? -1) }
        case .calories:
            return dishes.sorted {
                ($0.macros?.calories ?? .greatestFiniteMagnitude) < ($1.macros?.calories ?? .greatestFiniteMagnitude)
            }
        case .name:
            return dishes.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
        }
    }
}
