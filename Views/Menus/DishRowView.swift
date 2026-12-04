//
//  DishRowView.swift
//  One row in a menu list: name, station, and macro chips when nutrition exists.
//
import SwiftUI

struct DishRowView: View {
    let dish: Dish

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(dish.name).font(.headline)

            Text("\(dish.station) · \(dish.servingLabel)")
                .font(.caption)
                .foregroundStyle(.secondary)

            if let macros = dish.macros {
                MacroChipRow(macros: macros)
            } else {
                Text("Nutrition not available yet")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            if dish.isEstimate {
                Text("est.")
                    .font(.caption2.italic())
                    .foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 4)
    }
}
