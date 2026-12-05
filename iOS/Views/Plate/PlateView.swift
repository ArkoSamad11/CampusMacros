//
//  PlateView.swift
//  Today's plate, grouped by meal. "Log this plate" saves it and adds it to today's totals.
//
import SwiftUI

struct PlateView: View {
    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @Environment(\.palette) private var palette
    @State private var isLogging = false
    @State private var logError: String?
    @State private var didLog = false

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

    private var groups: [MealGroup] {
        MealPeriod.allCases.compactMap { meal in
            let items = plate.items.filter { $0.meal == meal }
            return items.isEmpty ? nil : MealGroup(meal: meal, items: items)
        }
    }

    var body: some View {
        NavigationStack {
            BrandedPage {
                Group {
                    if plate.items.isEmpty {
                        emptyState
                    } else {
                        plateList
                    }
                }
            }
            .alert("Couldn't log plate", isPresented: Binding(
                get: { logError != nil },
                set: { if !$0 { logError = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(logError ?? "")
            }
            .alert("Plate logged", isPresented: $didLog) {
                Button("OK", role: .cancel) {}
            } message: {
                Text("It's saved to your account and added to today's totals on Home.")
            }
        }
    }

    private var emptyState: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Today's Plate")
                .font(.campusPageTitle)
            Text("Add dishes from a menu and they'll show up here, grouped by meal.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Spacer()
        }
        .padding(.horizontal, 20)
        .padding(.top, 18)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private var plateList: some View {
        List {
            Text("Today's Plate")
                .font(.campusPageTitle)
                .foregroundStyle(.primary)
                .listRowInsets(EdgeInsets(top: 18, leading: 20, bottom: 8, trailing: 20))
                .listRowSeparator(.hidden)
                .listRowBackground(Color.clear)

            ForEach(groups) { group in
                Text(group.meal.displayName)
                    .font(.campusSection)
                    .foregroundStyle(.primary)
                    .listRowInsets(EdgeInsets(top: 14, leading: 20, bottom: 4, trailing: 20))
                    .listRowSeparator(.hidden)
                    .listRowBackground(Color.clear)

                ForEach(group.items) { item in
                    DishCard(
                        name: item.dish.name,
                        subtitle: subtitle(for: item),
                        macros: item.dish.macros == nil ? nil : item.macros
                    )
                    .listRowInsets(EdgeInsets(top: 6, leading: 16, bottom: 6, trailing: 16))
                    .listRowSeparator(.hidden)
                    .listRowBackground(Color.clear)
                    .contextMenu {
                        Button("Remove", role: .destructive) {
                            plate.remove(ids: [item.id])
                        }
                    }
                }
                .onDelete { offsets in
                    plate.remove(ids: offsets.map { group.items[$0].id })
                }
            }

            VStack(alignment: .leading, spacing: 10) {
                Text("Plate total")
                    .font(.headline)
                MacroChipRow(macros: plate.totals)
            }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .listRowInsets(EdgeInsets(top: 16, leading: 16, bottom: 8, trailing: 16))
            .listRowSeparator(.hidden)
            .listRowBackground(Color.clear)
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .background(palette.background)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            CampusPrimaryButton(title: isLogging ? "Logging…" : "Log this plate", isEnabled: !isLogging) {
                Task { await logPlate() }
            }
            .padding(.horizontal, 24)
            .padding(.top, 8)
            .padding(.bottom, 10)
            .background(palette.background)
        }
    }

    private func subtitle(for item: PlateItem) -> String {
        guard item.dish.macros != nil else { return "Nutrition not available yet" }
        let reason = Recommender.reason(for: item.macros, remaining: remaining, hideCalories: hideCalories)
        guard abs(item.portion - 1) > 0.001 else { return reason }
        return "\(portionLabel(item.portion)) · \(reason)"
    }

    private func logPlate() async {
        guard backend.session != nil else {
            logError = "Log in on the Profile tab to save this plate."
            return
        }
        let items = plate.items.map { MealPlanItemDraft(foodId: $0.dish.id, servings: $0.portion) }
        guard !items.isEmpty else { return }

        isLogging = true
        let meal = MealPeriod.current.displayName
        let date = ithacaDateString()
        let name = "\(meal) \(date)"
        do {
            let saved = try await store(name: name, date: date, items: items)
            plate.markPlateLogged(recorded: saved.totals)
            didLog = true
        } catch let error as APIError where error.statusCode == 409 {
            let stamped = "\(name) \(Date.now.formatted(date: .omitted, time: .shortened))"
            do {
                let saved = try await store(name: String(stamped.prefix(80)), date: date, items: items)
                plate.markPlateLogged(recorded: saved.totals)
                didLog = true
            } catch {
                logError = error.localizedDescription
            }
        } catch {
            logError = error.localizedDescription
        }
        isLogging = false
    }

    private func store(name: String, date: String, items: [MealPlanItemDraft]) async throws -> SavedMealPlan {
        try await backend.createMealPlan(name: name, date: date, items: items)
    }
}

private struct MealGroup: Identifiable {
    let meal: MealPeriod
    let items: [PlateItem]
    var id: String { meal.rawValue }
}
