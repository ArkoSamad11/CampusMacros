//
//  DishDetailView.swift
//  Portion picker and "Add to plate". Nutrition is only shown on the plate and by the assistant.
//
import SwiftUI

struct DishDetailView: View {
    let dish: Dish

    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @Environment(\.dismiss) private var dismiss
    @State private var portion: Double = 1.0
    @State private var isAdding = false

    private let portionOptions: [Double] = [0.5, 1.0, 1.5, 2.0]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(dish.name).font(.title2.bold())
                    Text(dish.station).foregroundStyle(.secondary)
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Portion").font(.headline)
                    Picker("Portion", selection: $portion) {
                        ForEach(portionOptions, id: \.self) { Text(portionLabel($0)).tag($0) }
                    }
                    .pickerStyle(.segmented)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
        }
        .navigationTitle("Dish")
        .navigationBarTitleDisplayMode(.inline)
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
            .disabled(isAdding)
            .padding()
            .background(.bar)
        }
    }

    /// Looks up the dish's nutrition first when it's missing, so the plate totals include it
    private func addToPlate() async {
        var dishToAdd = dish
        if dish.macros == nil && backend.session != nil {
            isAdding = true
            do {
                dishToAdd = try await backend.lookUpNutrition(for: dish)
            } catch {
                print("Error in DishDetailView.addToPlate: \(error)")
            }
            isAdding = false
        }
        plate.add(dishToAdd, portion: portion)
        dismiss()
    }
}
