//
//  HallMenuViewModel.swift
//  Loads one hall's menu for the selected meal and sorts it.
//
import Foundation
import Observation

enum SortOption: String, CaseIterable, Identifiable {
    case station = "Station"
    case name = "Name"

    var id: String { rawValue }
}

@Observable
@MainActor
final class HallMenuViewModel {
    let hall: DiningHall
    var selectedMeal: MealPeriod = .current
    var sortOption: SortOption = .station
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

    /// Writes a dish back after its nutrition arrives, so the menu row shows the same numbers.
    func update(_ dish: Dish) {
        guard case .loaded(var dishes) = state else { return }
        guard let index = dishes.firstIndex(where: { $0.rowID == dish.rowID }) else { return }
        dishes[index] = dish
        state = .loaded(dishes)
    }

    /// Station keeps the order the dining hall lists the dishes in.
    func visibleDishes(from dishes: [Dish]) -> [Dish] {
        switch sortOption {
        case .station:
            return dishes
        case .name:
            return dishes.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
        }
    }
}
