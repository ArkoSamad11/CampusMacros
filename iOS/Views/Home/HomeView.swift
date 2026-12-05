//
//  HomeView.swift
//  Today's progress, dishes ranked from live menus, and an assistant suggestion when logged in.
//
import SwiftUI

struct HomeView: View {
    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @State private var viewModel = HomeViewModel()
    @State private var savingMealID: String?
    @State private var savedMealIDs: Set<String> = []
    @State private var mealSaveError: String?

    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat

    private var remaining: Macros {
        let eaten = plate.todayTotals
        return Macros(calories: Double(calorieGoal) - eaten.calories,
                      protein: Double(proteinGoal) - eaten.protein,
                      carbs: Double(carbGoal) - eaten.carbs,
                      fat: Double(fatGoal) - eaten.fat)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    GoalsSummaryCard(title: "Today vs. goals", consumed: plate.todayTotals)

                    Text("Recommended for you")
                        .font(.title3.bold())

                    LoadStateView(state: viewModel.state, retry: { Task { await viewModel.load() } }) { dishes in
                        let ranked = Recommender.rank(dishes, remaining: remaining)
                        if ranked.isEmpty {
                            ContentUnavailableView(
                                "No dishes yet",
                                systemImage: "fork.knife",
                                description: Text("Open halls don't have nutrition data for this meal yet.")
                            )
                            .frame(maxWidth: .infinity)
                        } else {
                            ForEach(ranked) { dish in
                                NavigationLink(value: dish) {
                                    RecommendationCard(
                                        dish: dish,
                                        reason: Recommender.reason(for: dish, remaining: remaining)
                                    )
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }

                    Text("Assistant")
                        .font(.title3.bold())

                    if backend.session == nil {
                        Text("Log in on the Profile tab for an assistant suggestion.")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    } else {
                        LoadStateView(
                            state: viewModel.suggestion,
                            retry: { Task { await viewModel.loadSuggestion(remaining: remaining, backend: backend, isRefresh: true) } }
                        ) { result in
                            AssistantResultView(
                                result: result,
                                savingMealID: savingMealID,
                                savedMealIDs: savedMealIDs,
                                onAdd: add,
                                onSave: { meal in Task { await save(meal) } }
                            )
                        }
                    }
                }
                .padding()
            }
            .navigationTitle("Home")
            .navigationDestination(for: Dish.self) { dish in
                DishDetailView(dish: dish, onNutrition: viewModel.update)
            }
            .task { await viewModel.load() }
            .task(id: backend.session?.userId) {
                await viewModel.loadSuggestion(remaining: remaining, backend: backend)
            }
            .refreshable {
                await viewModel.load(isRefresh: true)
                await viewModel.loadSuggestion(remaining: remaining, backend: backend, isRefresh: true)
            }
            .alert("Couldn't save meal", isPresented: Binding(
                get: { mealSaveError != nil },
                set: { if !$0 { mealSaveError = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(mealSaveError ?? "")
            }
        }
    }

    private func add(_ meal: SuggestedMeal) {
        for item in meal.items {
            guard let macros = item.macros, item.servings > 0 else { continue }
            let dish = Dish(
                id: item.foodId,
                name: item.name,
                station: meal.hall,
                servingDescription: item.servingDescription,
                macros: macros.scaled(by: 1 / item.servings),
                source: nil,
                sourceName: nil
            )
            plate.add(dish, portion: item.servings)
        }
    }

    private func save(_ meal: SuggestedMeal) async {
        savingMealID = meal.id
        let items = meal.items.map { MealPlanItemDraft(foodId: $0.foodId, servings: $0.servings) }
        let base = String("\(meal.hall) \(meal.meal.capitalized)".prefix(80))
        do {
            try await store(name: base, date: meal.date, items: items)
            savedMealIDs.insert(meal.id)
        } catch let error as APIError where error.statusCode == 409 {
            let stamped = String("\(base) \(Date.now.formatted(date: .omitted, time: .shortened))".prefix(80))
            do {
                try await store(name: stamped, date: meal.date, items: items)
                savedMealIDs.insert(meal.id)
            } catch {
                mealSaveError = error.localizedDescription
            }
        } catch {
            mealSaveError = error.localizedDescription
        }
        savingMealID = nil
    }

    private func store(name: String, date: String, items: [MealPlanItemDraft]) async throws {
        _ = try await backend.createMealPlan(name: name, date: date, items: items)
    }
}

private struct RecommendationCard: View {
    let dish: Dish
    let reason: String

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(dish.name).font(.headline)
            Text(reason).font(.subheadline).foregroundStyle(.secondary)
            if let macros = dish.macros {
                MacroChipRow(macros: macros)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
    }
}

private struct AssistantResultView: View {
    let result: ChatResult
    let savingMealID: String?
    let savedMealIDs: Set<String>
    let onAdd: (SuggestedMeal) -> Void
    let onSave: (SuggestedMeal) -> Void

    /// Reads the reply as Markdown so **bold** names show in bold, keeping its line breaks.
    private var formattedReply: AttributedString {
        let options = AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        do {
            return try AttributedString(markdown: result.reply, options: options)
        } catch {
            return AttributedString(result.reply)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(formattedReply)
                .font(.body)
                .textSelection(.enabled)

            ForEach(result.mealPlans) { meal in
                VStack(alignment: .leading, spacing: 8) {
                    Text("\(meal.hall) · \(meal.meal.capitalized)")
                        .font(.headline)
                    ForEach(Array(meal.items.enumerated()), id: \.offset) { _, item in
                        VStack(alignment: .leading, spacing: 4) {
                            Text("\(portionLabel(item.servings)) \(item.name)")
                                .font(.subheadline)
                            if let macros = item.macros {
                                MacroChipRow(macros: macros)
                            }
                        }
                    }
                    Text("Meal total")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    MacroChipRow(macros: meal.totals)
                    HStack {
                        Button("Add to plate") { onAdd(meal) }
                            .buttonStyle(.borderedProminent)
                        if savedMealIDs.contains(meal.id) {
                            Label("Saved", systemImage: "checkmark")
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        } else {
                            Button("Save") { onSave(meal) }
                                .buttonStyle(.bordered)
                                .disabled(savingMealID == meal.id)
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding()
                .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
            }
        }
    }
}
