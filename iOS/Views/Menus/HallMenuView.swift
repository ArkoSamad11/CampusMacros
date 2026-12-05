//
//  HallMenuView.swift
//  One hall's menu, with a meal picker and dish cards.
//
import SwiftUI

struct HallMenuView: View {
    @Environment(PlateViewModel.self) private var plate
    @Environment(\.palette) private var palette
    @Environment(\.colorScheme) private var colorScheme
    @State private var viewModel: HallMenuViewModel

    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

    init(hall: DiningHall) {
        _viewModel = State(initialValue: HallMenuViewModel(hall: hall))
    }

    private var remaining: Macros {
        dailyRemaining(
            eaten: plate.todayTotals,
            calories: calorieGoal,
            protein: proteinGoal,
            carbs: carbGoal,
            fat: fatGoal
        )
    }

    var body: some View {
        VStack(spacing: 0) {
            DetailTopBar(title: viewModel.hall.name) {
                Menu {
                    Picker("Sort by", selection: $viewModel.sortOption) {
                        ForEach(SortOption.allCases) { option in
                            Text(option.rawValue).tag(option)
                        }
                    }
                } label: {
                    Image(systemName: "arrow.up.arrow.down")
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundStyle(.primary)
                        .frame(width: 44, height: 44)
                }
                .accessibilityLabel("Sort dishes")
            }

            CampusSegmentedControl(
                options: Array(MealPeriod.allCases),
                selection: $viewModel.selectedMeal,
                title: { $0.displayName },
                kind: .meal
            )
            .padding(.horizontal, 20)
            .padding(.top, 8)
            .padding(.bottom, 12)

            LoadStateView(state: viewModel.state, retry: { Task { await viewModel.load() } }) { dishes in
                let visible = viewModel.visibleDishes(from: dishes)
                if visible.isEmpty {
                    Text("Nothing is listed for this meal.")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                } else {
                    ScrollView {
                        LazyVStack(spacing: 12) {
                            ForEach(visible, id: \.rowID) { dish in
                                NavigationLink(value: dish) {
                                    DishCard(
                                        name: dish.name,
                                        subtitle: Recommender.reason(for: dish, remaining: remaining, hideCalories: hideCalories),
                                        macros: dish.macros
                                    )
                                }
                                .buttonStyle(.plain)
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.bottom, 20)
                    }
                    .refreshable { await viewModel.load(isRefresh: true) }
                }
            }
        }
        .background(palette.background.ignoresSafeArea())
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbarColorScheme(colorScheme == .dark ? .dark : .light, for: .navigationBar)
        .statusBarStyle(colorScheme == .dark ? .lightContent : .darkContent)
        .enableSwipeBack()
        .navigationDestination(for: Dish.self) { dish in
            DishDetailView(dish: dish, meal: viewModel.selectedMeal, onNutrition: viewModel.update)
        }
        .task(id: viewModel.selectedMeal) { await viewModel.load() }
    }
}
