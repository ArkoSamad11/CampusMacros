//
//  DishRowView.swift
//  One row in a menu list: the dish name, its nutrition, and its station.
//
import SwiftUI

struct DishRowView: View {
    let dish: Dish
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(dish.name).font(.headline)

            if let macros = dish.macros {
                ViewThatFits(in: .horizontal) {
                    MacroChipRow(macros: macros)
                    Text(macroSummary(macros, hideCalories: hideCalories))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            } else {
                Text("Nutrition not available yet")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Text(dish.station)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
    }
}
