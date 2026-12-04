//
//  PlateViewModel.swift
//  The "tray" of dishes the user is considering, plus what they've logged today.
//  Shared across the whole app via the SwiftUI environment (see CampusMacrosApp).
//
import Foundation
import Observation
import SwiftUI

@Observable
@MainActor
final class PlateViewModel {
    private(set) var items: [PlateItem] = []

    /// Macros from plates logged earlier, saved on this device so they survive an app restart.
    private var loggedMacros: Macros = .zero
    private var loggedDate = ""

    init() {
        loadLog()
    }

    /// Running macro total for everything on the plate.
    var totals: Macros {
        items.reduce(.zero) { $0 + $1.macros }
    }

    /// What was logged today. Starts over at zero on a new day (Ithaca time).
    var loggedToday: Macros {
        loggedDate == ithacaDateString() ? loggedMacros : .zero
    }

    /// Today's logged plates plus whatever is on the plate now. Home compares this to the goals.
    var todayTotals: Macros {
        loggedToday + totals
    }

    func add(_ dish: Dish, portion: Double) {
        items.append(PlateItem(dish: dish, portion: portion))
    }

    /// Used by SwiftUI's swipe-to-delete (`.onDelete`).
    func remove(at offsets: IndexSet) {
        items.remove(atOffsets: offsets)
    }

    func clear() {
        items.removeAll()
    }

    /// Call after the server has saved the plate: adds it to today's log and empties the plate.
    func markPlateLogged() {
        loggedMacros = loggedToday + totals
        loggedDate = ithacaDateString()
        saveLog()
        clear()
    }

    // MARK: - Saving the log

    private func loadLog() {
        let defaults = UserDefaults.standard
        loggedDate = defaults.string(forKey: AppStorageKey.loggedDate) ?? ""
        if let data = defaults.data(forKey: AppStorageKey.loggedMacros),
           let saved = try? JSONDecoder().decode(Macros.self, from: data) {
            loggedMacros = saved
        }
    }

    private func saveLog() {
        let defaults = UserDefaults.standard
        defaults.set(loggedDate, forKey: AppStorageKey.loggedDate)
        if let data = try? JSONEncoder().encode(loggedMacros) {
            defaults.set(data, forKey: AppStorageKey.loggedMacros)
        }
    }
}
