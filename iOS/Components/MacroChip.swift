//
//  MacroChip.swift
//  Rounded nutrition tile, plus a row that shows protein, carbs, fat, and calories.
//
import SwiftUI

struct MacroChip: View {
    let title: String
    let value: String
    let colors: ChipColors

    var body: some View {
        VStack(spacing: 2) {
            Text(value)
                .font(.system(size: 15, weight: .semibold))
                .contentTransition(.numericText())
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            Text(title)
                .font(.system(size: 11, weight: .medium))
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .foregroundStyle(colors.foreground)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 10)
        .padding(.horizontal, 4)
        .background(colors.background, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

/// Protein, carbs, fat, then calories unless the Profile display setting hides them.
struct MacroChipRow: View {
    let macros: Macros
    @Environment(\.palette) private var palette
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

    var body: some View {
        HStack(spacing: 8) {
            MacroChip(title: "Protein", value: "\(macros.protein.rounded0) g", colors: palette.proteinChip)
            MacroChip(title: "Carbs", value: "\(macros.carbs.rounded0) g", colors: palette.carbChip)
            MacroChip(title: "Fat", value: "\(macros.fat.rounded0) g", colors: palette.fatChip)
            if !hideCalories {
                MacroChip(title: "kcal", value: macros.calories.rounded0, colors: palette.calorieChip)
            }
        }
        .animation(.snappy(duration: 0.25), value: macros)
    }
}
