//
//  Theme.swift
//  Colors for the light and dark palettes. Nutrition chips stay recognizable in both.
//
import SwiftUI

struct ChipColors: Equatable {
    let background: Color
    let foreground: Color
}

struct CampusPalette: Equatable {
    let brand: Color
    let background: Color
    let card: Color
    let searchField: Color
    let portionTrack: Color
    let portionSelected: Color
    let mealTrack: Color
    let mealSelected: Color
    let hairline: Color
    let tabBar: Color
    let tabSelected: Color
    let tabUnselected: Color
    let gaugeTrack: Color
    let gaugeFill: Color
    let barTrack: Color
    let proteinBar: Color
    let carbBar: Color
    let fatBar: Color
    let proteinChip: ChipColors
    let carbChip: ChipColors
    let fatChip: ChipColors
    let calorieChip: ChipColors
    let toastBackground: Color
    let toastText: Color
    let open: Color
    let closed: Color

    static let brand = Color(red: 1.0, green: 0.3569, blue: 0.3765)

    static let light = CampusPalette(
        brand: brand,
        background: .white,
        card: Color(red: 0.957, green: 0.961, blue: 0.973),
        searchField: Color(red: 0.945, green: 0.945, blue: 0.957),
        portionTrack: .white,
        portionSelected: Color(red: 0.890, green: 0.894, blue: 0.918),
        mealTrack: Color(red: 0.933, green: 0.933, blue: 0.949),
        mealSelected: Color(red: 0.847, green: 0.847, blue: 0.871),
        hairline: Color(red: 0.902, green: 0.902, blue: 0.922),
        tabBar: .white,
        tabSelected: Color(red: 0.110, green: 0.110, blue: 0.118),
        tabUnselected: Color(red: 0.690, green: 0.690, blue: 0.710),
        gaugeTrack: Color(red: 0.894, green: 0.894, blue: 0.914),
        gaugeFill: Color(red: 0.420, green: 0.760, blue: 0.455),
        barTrack: Color(red: 0.910, green: 0.910, blue: 0.925),
        proteinBar: Color(red: 0.941, green: 0.659, blue: 0.639),
        carbBar: Color(red: 0.910, green: 0.780, blue: 0.455),
        fatBar: Color(red: 0.490, green: 0.670, blue: 0.910),
        proteinChip: ChipColors(
            background: Color(red: 0.953, green: 0.698, blue: 0.671),
            foreground: Color(red: 0.420, green: 0.200, blue: 0.180)
        ),
        carbChip: ChipColors(
            background: Color(red: 0.941, green: 0.827, blue: 0.604),
            foreground: Color(red: 0.400, green: 0.300, blue: 0.080)
        ),
        fatChip: ChipColors(
            background: Color(red: 0.435, green: 0.643, blue: 0.918),
            foreground: .white
        ),
        calorieChip: ChipColors(
            background: Color(red: 0.490, green: 0.733, blue: 0.455),
            foreground: .white
        ),
        toastBackground: Color(red: 0.165, green: 0.165, blue: 0.188),
        toastText: .white,
        open: Color(red: 0.204, green: 0.780, blue: 0.349),
        closed: Color(red: 0.780, green: 0.780, blue: 0.800)
    )

    static let dark = CampusPalette(
        brand: brand,
        background: Color(red: 0.071, green: 0.075, blue: 0.094),
        card: Color(red: 0.133, green: 0.141, blue: 0.173),
        searchField: Color(red: 0.165, green: 0.173, blue: 0.204),
        portionTrack: Color(red: 0.090, green: 0.094, blue: 0.118),
        portionSelected: Color(red: 0.227, green: 0.239, blue: 0.282),
        mealTrack: Color(red: 0.165, green: 0.173, blue: 0.204),
        mealSelected: Color(red: 0.290, green: 0.302, blue: 0.353),
        hairline: Color(red: 0.204, green: 0.212, blue: 0.247),
        tabBar: Color(red: 0.071, green: 0.075, blue: 0.094),
        tabSelected: Color(red: 0.961, green: 0.965, blue: 0.973),
        tabUnselected: Color(red: 0.545, green: 0.553, blue: 0.600),
        gaugeTrack: Color(red: 0.204, green: 0.212, blue: 0.247),
        gaugeFill: Color(red: 0.455, green: 0.780, blue: 0.490),
        barTrack: Color(red: 0.204, green: 0.212, blue: 0.247),
        proteinBar: Color(red: 0.780, green: 0.490, blue: 0.470),
        carbBar: Color(red: 0.780, green: 0.650, blue: 0.380),
        fatBar: Color(red: 0.420, green: 0.580, blue: 0.820),
        proteinChip: ChipColors(
            background: Color(red: 0.620, green: 0.400, blue: 0.380),
            foreground: Color(red: 1.0, green: 0.930, blue: 0.910)
        ),
        carbChip: ChipColors(
            background: Color(red: 0.580, green: 0.470, blue: 0.280),
            foreground: Color(red: 1.0, green: 0.960, blue: 0.860)
        ),
        fatChip: ChipColors(
            background: Color(red: 0.280, green: 0.450, blue: 0.700),
            foreground: .white
        ),
        calorieChip: ChipColors(
            background: Color(red: 0.300, green: 0.520, blue: 0.340),
            foreground: .white
        ),
        toastBackground: Color(red: 0.945, green: 0.949, blue: 0.961),
        toastText: Color(red: 0.110, green: 0.110, blue: 0.118),
        open: Color(red: 0.300, green: 0.840, blue: 0.460),
        closed: Color(red: 0.420, green: 0.430, blue: 0.470)
    )
}

private struct CampusPaletteKey: EnvironmentKey {
    static let defaultValue = CampusPalette.light
}

extension EnvironmentValues {
    var palette: CampusPalette {
        get { self[CampusPaletteKey.self] }
        set { self[CampusPaletteKey.self] = newValue }
    }
}

extension Font {
    static let campusPageTitle: Font = .system(size: 32, weight: .bold)
    static let campusSection: Font = .system(size: 20, weight: .bold)
}

struct CampusPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .opacity(configuration.isPressed ? 0.72 : 1)
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
    }
}
