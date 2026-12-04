//
//  DishDetailView.swift
//  Portion picker, scaled macros, where the numbers came from, and "Add to plate".
//
import SwiftUI

struct DishDetailView: View {
    let dish: Dish

    @Environment(PlateViewModel.self) private var plate
    @Environment(\.dismiss) private var dismiss
    @State private var portion: Double = 1.0

    private let portionOptions: [Double] = [0.5, 1.0, 1.5, 2.0]

    private var scaledMacros: Macros? { dish.macros?.scaled(by: portion) }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(dish.name).font(.title2.bold())
                    Text("\(dish.station) · 1× = \(dish.servingLabel)")
                        .foregroundStyle(.secondary)
                }

                if let scaledMacros {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Portion").font(.headline)
                        Picker("Portion", selection: $portion) {
                            ForEach(portionOptions, id: \.self) { Text(portionLabel($0)).tag($0) }
                        }
                        .pickerStyle(.segmented)
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text(dish.isEstimate ? "Estimated nutrition" : "Nutrition").font(.headline)
                        MacroChipRow(macros: scaledMacros)
                    }
                } else {
                    Text("No nutrition data for this dish yet. The server fills it in over time, so check back later.")
                        .foregroundStyle(.secondary)
                }

                if let source = dish.source {
                    VStack(alignment: .leading, spacing: 4) {
                        Label(source.label, systemImage: dish.isEstimate ? "sparkles" : "checkmark.seal")
                        if let sourceName = dish.sourceName, !sourceName.isEmpty {
                            Text(sourceName)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                    .font(.subheadline)
                }
            }
            .padding()
        }
        .navigationTitle("Dish")
        .navigationBarTitleDisplayMode(.inline)
        .safeAreaInset(edge: .bottom) {
            Button {
                plate.add(dish, portion: portion)
                dismiss()
            } label: {
                Text("Add \(portionLabel(portion)) to plate")
                    .font(.headline)
                    .frame(maxWidth: .infinity)
                    .padding()
                    .background(dish.macros == nil ? Color.gray : Color.accentColor, in: RoundedRectangle(cornerRadius: 12))
                    .foregroundStyle(.white)
            }
            .disabled(dish.macros == nil)
            .padding()
            .background(.bar)
        }
    }
}
