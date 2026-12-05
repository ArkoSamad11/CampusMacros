//
//  HallMenuView.swift
//  Tab 2, screen 2: one hall's menu with a meal picker and sort order.
//
import SwiftUI

struct HallMenuView: View {
    // `@State` + a custom init lets us build the view model with the hall passed in.
    @State private var viewModel: HallMenuViewModel

    init(hall: DiningHall) {
        _viewModel = State(initialValue: HallMenuViewModel(hall: hall))
    }

    var body: some View {
        VStack(spacing: 0) {
            // Breakfast / Lunch / Dinner switcher
            Picker("Meal", selection: $viewModel.selectedMeal) {
                ForEach(MealPeriod.allCases) { meal in
                    Text(meal.displayName).tag(meal)
                }
            }
            .pickerStyle(.segmented)
            .padding()

            LoadStateView(state: viewModel.state, retry: { Task { await viewModel.load() } }) { dishes in
                let visible = viewModel.visibleDishes(from: dishes)
                if visible.isEmpty {
                    ContentUnavailableView("No dishes", systemImage: "fork.knife",
                                           description: Text("Nothing is listed for this meal."))
                } else {
                    List(visible, id: \.rowID) { dish in
                        NavigationLink(value: dish) { DishRowView(dish: dish) }
                    }
                    .listStyle(.plain)
                    .refreshable { await viewModel.load(isRefresh: true) }
                }
            }
        }
        .navigationTitle(viewModel.hall.name)
        .navigationBarTitleDisplayMode(.inline)
        .navigationDestination(for: Dish.self) { dish in
            DishDetailView(dish: dish, onNutrition: viewModel.update)
        }
        // `task(id:)` re-runs whenever the selected meal changes (and cancels the old request).
        .task(id: viewModel.selectedMeal) { await viewModel.load() }
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Menu {
                    Picker("Sort by", selection: $viewModel.sortOption) {
                        ForEach(SortOption.allCases) { Text($0.rawValue).tag($0) }
                    }
                } label: {
                    Image(systemName: "arrow.up.arrow.down")
                }
            }
        }
    }
}
