//
//  DishCard.swift
//  The rounded dish summary used on Home, menus, and the plate.
//
import SwiftUI

struct DishCard: View {
    let name: String
    let subtitle: String
    let macros: Macros?

    @Environment(\.palette) private var palette

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(name)
                .font(.headline)
                .foregroundStyle(.primary)
                .multilineTextAlignment(.leading)
            if !subtitle.isEmpty {
                Text(subtitle)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.leading)
            }
            if let macros {
                MacroChipRow(macros: macros)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}
