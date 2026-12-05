//
//  DishRowView.swift
//  One row in a menu list: the dish name and its station.
//
import SwiftUI

struct DishRowView: View {
    let dish: Dish

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(dish.name).font(.headline)

            Text(dish.station)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
    }
}
