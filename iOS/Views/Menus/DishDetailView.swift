//
//  DishDetailView.swift
//  Portion picker and "Add to plate". Nutrition is shown for the portion before it's added.
//
import SwiftUI

struct DishDetailView: View {
    let dish: Dish
    var onNutrition: (Dish) -> Void = { _ in }

    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @Environment(\.dismiss) private var dismiss
    @State private var resolved: Dish
    @State private var portion: Double = 1.0
    @State private var isLookingUp = false
    @State private var isAdding = false

    private let portionOptions: [Double] = [0.5, 1.0, 1.5, 2.0]

    init(dish: Dish, onNutrition: @escaping (Dish) -> Void = { _ in }) {
        self.dish = dish
        self.onNutrition = onNutrition
        _resolved = State(initialValue: dish)
    }

    private var portionMacros: Macros? {
        resolved.macros?.scaled(by: portion)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(resolved.name).font(.title2.bold())
                    Text(resolved.station).foregroundStyle(.secondary)
                    if let serving = resolved.servingDescription, !serving.isEmpty {
                        Text("Serving: \(serving)")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    if let sourceName = resolved.sourceName, resolved.macros != nil {
                        Text(sourceName)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Portion").font(.headline)
                    Picker("Portion", selection: $portion) {
                        ForEach(portionOptions, id: \.self) { Text(portionLabel($0)).tag($0) }
                    }
                    .pickerStyle(.segmented)
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Nutrition for \(portionLabel(portion))").font(.headline)
                    if let macros = portionMacros {
                        MacroChipRow(macros: macros)
                    } else if isLookingUp {
                        ProgressView("Estimating nutrition…")
                    } else {
                        Text("Nutrition not available yet")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
        }
        .navigationTitle("Dish")
        .navigationBarTitleDisplayMode(.inline)
        .task { await loadNutritionIfNeeded() }
        .safeAreaInset(edge: .bottom) {
            Button {
                Task { await addToPlate() }
            } label: {
                Group {
                    if isAdding {
                        ProgressView().tint(.white)
                    } else {
                        Text("Add \(portionLabel(portion)) to plate").font(.headline)
                    }
                }
                .frame(maxWidth: .infinity)
                .padding()
                .background(Color.accentColor, in: RoundedRectangle(cornerRadius: 12))
                .foregroundStyle(.white)
            }
            .disabled(isAdding || isLookingUp)
            .padding()
            .background(.bar)
        }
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
        plate.add(resolved, portion: portion)
        dismiss()
    }
}
