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
    @State private var prompt = ""

    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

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
        NavigationStack {
            BrandedPage {
                ScrollView {
                    VStack(alignment: .leading, spacing: 22) {
                        Text("Home")
                            .font(.campusPageTitle)

                        GoalsSummaryCard(title: "Today's Progress", consumed: plate.todayTotals)

                        Text("Recommended for you")
                            .font(.campusSection)

                        LoadStateView(state: viewModel.state, retry: { Task { await viewModel.load() } }) { dishes in
                            let ranked = Recommender.rank(dishes, remaining: remaining)
                            if ranked.isEmpty {
                                Text("No dishes yet. Open halls don't have nutrition data for this meal.")
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                            } else {
                                VStack(spacing: 12) {
                                    ForEach(ranked) { dish in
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
                            }
                        }

                        Text("Assistant")
                            .font(.campusSection)

                        if backend.session == nil {
                            Text("Log in on the Profile tab for an assistant suggestion.")
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        } else {
                            HStack(spacing: 10) {
                                TextField("Ask the assistant", text: $prompt)
                                    .textFieldStyle(.roundedBorder)
                                    .submitLabel(.send)
                                    .onSubmit(sendPrompt)
                                Button("Send", action: sendPrompt)
                                    .buttonStyle(.borderedProminent)
                                    .disabled(prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                            }

                            if let question = viewModel.question {
                                Text("You asked: \(question)")
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                            }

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
                    .padding(.horizontal, 20)
                    .padding(.top, 18)
                    .padding(.bottom, 28)
                }
                .refreshable {
                    await viewModel.load(isRefresh: true)
                    await viewModel.loadSuggestion(remaining: remaining, backend: backend, isRefresh: true)
                }
            }
            .navigationDestination(for: Dish.self) { dish in
                DishDetailView(dish: dish, meal: .current, onNutrition: viewModel.update)
            }
            .task { await viewModel.load() }
            .task(id: backend.session?.userId) {
                await viewModel.loadSuggestion(remaining: remaining, backend: backend)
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

    private func sendPrompt() {
        let message = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        if message.isEmpty {
            return
        }
        prompt = ""
        Task { await viewModel.ask(message, backend: backend) }
    }

    private func add(_ meal: SuggestedMeal) {
        let period = MealPeriod(rawValue: meal.meal.lowercased()) ?? .current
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
            plate.add(dish, portion: item.servings, meal: period)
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

private struct AssistantResultView: View {
    let result: ChatResult
    let savingMealID: String?
    let savedMealIDs: Set<String>
    let onAdd: (SuggestedMeal) -> Void
    let onSave: (SuggestedMeal) -> Void

    @Environment(\.palette) private var palette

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
                .foregroundStyle(.primary)
                .textSelection(.enabled)

            ForEach(result.mealPlans) { meal in
                VStack(alignment: .leading, spacing: 10) {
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
                    HStack(spacing: 10) {
                        Button {
                            onAdd(meal)
                        } label: {
                            Text("Add to plate")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(.white)
                                .padding(.horizontal, 14)
                                .padding(.vertical, 8)
                                .background(palette.brand, in: Capsule())
                        }
                        .buttonStyle(.plain)
                        if savedMealIDs.contains(meal.id) {
                            Label("Saved", systemImage: "checkmark")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(.secondary)
                        } else {
                            Button {
                                onSave(meal)
                            } label: {
                                Text(savingMealID == meal.id ? "Saving…" : "Save")
                                    .font(.subheadline.weight(.semibold))
                                    .foregroundStyle(palette.brand)
                                    .padding(.horizontal, 14)
                                    .padding(.vertical, 8)
                                    .background(Capsule().stroke(palette.brand, lineWidth: 1.5))
                            }
                            .buttonStyle(.plain)
                            .disabled(savingMealID == meal.id)
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(16)
                .background(palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            }
        }
    }
}
