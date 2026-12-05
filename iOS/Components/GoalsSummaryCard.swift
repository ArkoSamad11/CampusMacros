//
//  GoalsSummaryCard.swift
//  Semicircle calorie gauge and thin macro bars for today's progress.
//
import SwiftUI

struct GoalsSummaryCard: View {
    let title: String
    let consumed: Macros

    @Environment(\.palette) private var palette
    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(title)
                .font(.campusSection)
                .foregroundStyle(.primary)

            if !hideCalories {
                CalorieGauge(consumed: consumed.calories, goal: Double(calorieGoal))
            }

            HStack(alignment: .top, spacing: 14) {
                MacroBar(title: "Protein", consumed: consumed.protein, goal: Double(proteinGoal), tint: palette.proteinBar)
                MacroBar(title: "Carbs", consumed: consumed.carbs, goal: Double(carbGoal), tint: palette.carbBar)
                MacroBar(title: "Fat", consumed: consumed.fat, goal: Double(fatGoal), tint: palette.fatBar)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct CalorieGauge: View {
    let consumed: Double
    let goal: Double

    @Environment(\.palette) private var palette

    private var isOver: Bool { goal > 0 && consumed > goal }
    private var progress: Double {
        guard goal > 0 else { return 0 }
        return min(max(consumed / goal, 0), 1)
    }
    private var remaining: Double { max(goal - consumed, 0) }
    private var sideValue: String { isOver ? (consumed - goal).rounded0 : remaining.rounded0 }
    private var sideCaption: String { isOver ? "Over" : "Remaining" }

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            sideColumn(value: sideValue, caption: sideCaption, emphasize: isOver)
            ZStack(alignment: .bottom) {
                SemicircleGauge(progress: progress, over: isOver)
                    .aspectRatio(2.05, contentMode: .fit)
                VStack(spacing: 0) {
                    Text(consumed.rounded0)
                        .font(.system(size: 34, weight: .bold))
                        .monospacedDigit()
                        .contentTransition(.numericText())
                        .foregroundStyle(.primary)
                    Text("Calories")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                .offset(y: 6)
            }
            .frame(maxWidth: .infinity)
            sideColumn(value: goal.rounded0, caption: "Goal", emphasize: false)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
    }

    private var accessibilityText: String {
        if isOver {
            return "\(consumed.rounded0) calories, \(sideValue) over the goal of \(goal.rounded0)"
        }
        return "\(consumed.rounded0) calories, \(remaining.rounded0) remaining of \(goal.rounded0)"
    }

    private func sideColumn(value: String, caption: String, emphasize: Bool) -> some View {
        VStack(spacing: 2) {
            Text(value)
                .font(.system(size: 18, weight: .bold))
                .monospacedDigit()
                .foregroundStyle(emphasize ? palette.brand : Color.primary)
            Text(caption)
                .font(.caption2)
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
        .frame(width: 72)
    }
}

private struct SemicircleGauge: View {
    var progress: Double
    var over: Bool
    var lineWidth: CGFloat = 14

    @Environment(\.palette) private var palette

    var body: some View {
        ZStack {
            Semicircle()
                .stroke(palette.gaugeTrack, style: StrokeStyle(lineWidth: lineWidth, lineCap: .round))
            Semicircle()
                .trim(from: 0, to: CGFloat(progress))
                .stroke(over ? palette.brand : palette.gaugeFill, style: StrokeStyle(lineWidth: lineWidth, lineCap: .round))
        }
        .padding(.top, lineWidth / 2)
        .padding(.horizontal, lineWidth / 2)
        .animation(.easeOut(duration: 0.45), value: progress)
    }
}

/// Top half of a circle, starting at the left so progress fills clockwise across the top.
private struct Semicircle: Shape {
    func path(in rect: CGRect) -> Path {
        var path = Path()
        let radius = min(rect.width / 2, rect.height)
        path.addArc(
            center: CGPoint(x: rect.midX, y: rect.maxY),
            radius: radius,
            startAngle: .degrees(180),
            endAngle: .degrees(0),
            clockwise: false
        )
        return path
    }
}

private struct MacroBar: View {
    let title: String
    let consumed: Double
    let goal: Double
    let tint: Color

    @Environment(\.palette) private var palette

    private var fraction: Double {
        guard goal > 0 else { return 0 }
        return min(max(consumed / goal, 0), 1)
    }

    var body: some View {
        VStack(spacing: 6) {
            Text(title)
                .font(.subheadline)
                .foregroundStyle(.primary)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
            Capsule()
                .fill(palette.barTrack)
                .frame(height: 6)
                .overlay(alignment: .leading) {
                    Capsule()
                        .fill(tint)
                        .frame(height: 6)
                        .scaleEffect(x: fraction == 0 ? 0.001 : fraction, y: 1, anchor: .leading)
                        .opacity(fraction == 0 ? 0 : 1)
                }
                .clipShape(Capsule())
                .animation(.easeOut(duration: 0.35), value: fraction)
            Text("\(consumed.rounded0)/\(goal.rounded0) g")
                .font(.caption)
                .foregroundStyle(.secondary)
                .monospacedDigit()
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(title), \(consumed.rounded0) of \(goal.rounded0) grams")
    }
}
