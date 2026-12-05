//
//  PlateView.swift
//  The running plate. "Log this plate" saves it on the server and adds it to today's totals.
//
import SwiftUI

struct PlateView: View {
    @Environment(PlateViewModel.self) private var plate
    @Environment(Backend.self) private var backend
    @State private var isLogging = false
    @State private var logError: String?
    @State private var didLog = false

    var body: some View {
        NavigationStack {
            Group {
                if plate.items.isEmpty {
                    ContentUnavailableView(
                        "Your plate is empty",
                        systemImage: "fork.knife",
                        description: Text("Add dishes from a menu to see your running macro total.")
                    )
                } else {
                    List {
                        Section("On your plate") {
                            ForEach(plate.items) { item in
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack {
                                        Text(item.dish.name).font(.headline)
                                        Spacer()
                                        Text(portionLabel(item.portion)).foregroundStyle(.secondary)
                                    }
                                    if item.dish.macros != nil {
                                        MacroChipRow(macros: item.macros)
                                    } else {
                                        Text("No nutrition data was found for this dish.")
                                            .font(.caption)
                                            .foregroundStyle(.secondary)
                                    }
                                }
                                .padding(.vertical, 4)
                            }
                            .onDelete(perform: plate.remove(at:))
                        }

                        Section {
                            GoalsSummaryCard(title: "Plate total vs. goals", consumed: plate.totals)
                                .listRowInsets(EdgeInsets())
                        }

                        Section {
                            Button {
                                Task { await logPlate() }
                            } label: {
                                if isLogging {
                                    ProgressView()
                                } else {
                                    Text("Log this plate")
                                }
                            }
                            .disabled(isLogging)
                        }
                    }
                }
            }
            .navigationTitle("Plate")
            .alert("Couldn't log plate", isPresented: Binding(
                get: { logError != nil },
                set: { if !$0 { logError = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(logError ?? "")
            }
            .alert("Plate logged", isPresented: $didLog) {
                Button("OK", role: .cancel) {}
            } message: {
                Text("It's saved to your account and added to today's totals on Home.")
            }
        }
    }

    private func logPlate() async {
        guard backend.session != nil else {
            logError = "Log in on the Profile tab to save this plate."
            return
        }
        let items = plate.items.map { MealPlanItemDraft(foodId: $0.dish.id, servings: $0.portion) }
        guard !items.isEmpty else { return }

        isLogging = true
        let meal = MealPeriod.current.displayName
        let date = ithacaDateString()
        let name = "\(meal) \(date)"
        do {
            let saved = try await store(name: name, date: date, items: items)
            plate.markPlateLogged(recorded: saved.totals)
            didLog = true
        } catch let error as APIError where error.statusCode == 409 {
            let stamped = "\(name) \(Date.now.formatted(date: .omitted, time: .shortened))"
            do {
                let saved = try await store(name: String(stamped.prefix(80)), date: date, items: items)
                plate.markPlateLogged(recorded: saved.totals)
                didLog = true
            } catch {
                logError = error.localizedDescription
            }
        } catch {
            logError = error.localizedDescription
        }
        isLogging = false
    }

    private func store(name: String, date: String, items: [MealPlanItemDraft]) async throws -> SavedMealPlan {
        try await backend.createMealPlan(name: name, date: date, items: items)
    }
}
