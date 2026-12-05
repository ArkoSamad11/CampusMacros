//
//  DishDetailView.swift
//  Portion picker and "Add to plate". Nutrition is shown for the chosen portion.
//
import SwiftUI

struct DishDetailView: View {
    let onNutrition: (Dish) -> Void
    let meal: MealPeriod

    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @Environment(ToastCenter.self) private var toast
    @Environment(\.palette) private var palette
    @Environment(\.colorScheme) private var colorScheme
    @State private var resolved: Dish
    @State private var portion: Double = 1.0
    @State private var isLookingUp = false
    @State private var addedTick = 0

    private let portionOptions: [Double] = [0.5, 1.0, 1.5, 2.0]

    init(dish: Dish, meal: MealPeriod = .current, onNutrition: @escaping (Dish) -> Void) {
        self.onNutrition = onNutrition
        self.meal = meal
        _resolved = State(initialValue: dish)
    }

    private var portionMacros: Macros? {
        resolved.macros?.scaled(by: portion)
    }

    private var subtitle: String {
        let serving = resolved.servingDescription?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let station = resolved.station.trimmingCharacters(in: .whitespacesAndNewlines)
        switch (station.isEmpty, serving.isEmpty) {
        case (true, true):
            return ""
        case (false, true):
            return station
        case (true, false):
            return serving
        case (false, false):
            return "\(station) · 1x: \(serving)"
        }
    }

    private var addTitle: String {
        if isLookingUp { return "Estimating nutrition…" }
        return "Add \(portionLabel(portion)) to plate"
    }

    var body: some View {
        VStack(spacing: 0) {
            DetailTopBar(title: "Dish")
                .padding(.bottom, 8)

            VStack(alignment: .leading, spacing: 22) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(resolved.name)
                        .font(.system(size: 28, weight: .bold))
                        .foregroundStyle(.primary)
                    if !subtitle.isEmpty {
                        Text(subtitle)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Portion")
                        .font(.headline)
                    CampusSegmentedControl(
                        options: portionOptions,
                        selection: $portion,
                        title: portionOptionLabel,
                        kind: .portion
                    )
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Estimated Nutrition")
                        .font(.headline)
                    if let macros = portionMacros {
                        MacroChipRow(macros: macros)
                            .animation(.snappy(duration: 0.25), value: portion)
                    } else if isLookingUp {
                        ProgressView("Estimating nutrition…")
                            .frame(maxWidth: .infinity, alignment: .leading)
                    } else {
                        Text("Nutrition not available yet")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    if let sourceName = resolved.sourceName, resolved.macros != nil {
                        Text(sourceName)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Spacer(minLength: 0)
            }
            .padding(20)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .background(palette.card, in: RoundedRectangle(cornerRadius: 28, style: .continuous))
            .padding(.horizontal, 16)

            CampusPrimaryButton(title: addTitle, isEnabled: !isLookingUp) {
                Task { await addToPlate() }
            }
            .padding(.horizontal, 24)
            .padding(.top, 16)
            .padding(.bottom, 12)
            .sensoryFeedback(.success, trigger: addedTick)
        }
        .background(palette.background.ignoresSafeArea())
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbarColorScheme(colorScheme == .dark ? .dark : .light, for: .navigationBar)
        .statusBarStyle(colorScheme == .dark ? .lightContent : .darkContent)
        .enableSwipeBack()
        .task { await loadNutritionIfNeeded() }
    }

    /// Loads a missing estimate before the dish is added, so the plate total includes it.
    private func loadNutritionIfNeeded() async {
        guard resolved.macros == nil, !isLookingUp else { return }
        isLookingUp = true
        defer { isLookingUp = false }
        do {
            resolved = try await backend.lookUpNutrition(for: resolved)
            onNutrition(resolved)
        } catch {
            print("Error in DishDetailView.loadNutritionIfNeeded: \(error)")
        }
    }

    private func addToPlate() async {
        if resolved.macros == nil {
            await loadNutritionIfNeeded()
        }
        plate.add(resolved, portion: portion, meal: meal)
        addedTick += 1
        toast.show("\(portionLabel(portion)) \(resolved.name) added to Today's Plate!")
    }
}
