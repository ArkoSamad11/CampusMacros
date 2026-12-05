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

    /// Plates logged earlier today, saved on the device so they survive a restart.
    private var loggedMacros: Macros = .zero
    private var loggedDate = ""

    init() {
        loadLog()
    }

    /// Running macro total for everything on the plate.
    var totals: Macros {
        items.reduce(.zero) { $0 + $1.macros }
    }

    /// Starts over at zero on a new day (Ithaca time).
    var loggedToday: Macros {
        if loggedDate == ithacaDateString() {
            return loggedMacros
        }
        return .zero
    }

    /// Logged plates plus the current plate, which Home compares to the goals.
    var todayTotals: Macros {
        loggedToday + totals
    }

    func add(_ dish: Dish, portion: Double, meal: MealPeriod = .current) {
        items.append(PlateItem(dish: dish, portion: portion, meal: meal))
    }

    /// Used by SwiftUI's swipe-to-delete (`.onDelete`).
    func remove(at offsets: IndexSet) {
        items.remove(atOffsets: offsets)
    }

    func remove(ids: [UUID]) {
        guard !ids.isEmpty else { return }
        items.removeAll { ids.contains($0.id) }
    }

    func clear() {
        items.removeAll()
    }

    /// Adds the plate to today's log and empties it, after the server saves it.
    /// `recorded` is the total the server stored, which is used unless it's still empty.
    func markPlateLogged(recorded: Macros? = nil) {
        var counted = totals
        if let recorded, recorded.calories + recorded.protein + recorded.carbs + recorded.fat > 0 {
            counted = recorded
        }
        loggedMacros = loggedToday + counted
        loggedDate = ithacaDateString()
        saveLog()
        clear()
    }

    // MARK: - Saving the log

    private func loadLog() {
        let defaults = UserDefaults.standard
        loggedDate = defaults.string(forKey: AppStorageKey.loggedDate) ?? ""
        guard let data = defaults.data(forKey: AppStorageKey.loggedMacros) else {
            return
        }
        do {
            loggedMacros = try JSONDecoder().decode(Macros.self, from: data)
        } catch {
            print("Error in PlateViewModel.loadLog: \(error)")
        }
    }

    private func saveLog() {
        let defaults = UserDefaults.standard
        defaults.set(loggedDate, forKey: AppStorageKey.loggedDate)
        do {
            let data = try JSONEncoder().encode(loggedMacros)
            defaults.set(data, forKey: AppStorageKey.loggedMacros)
        } catch {
            print("Error in PlateViewModel.saveLog: \(error)")
        }
    }
}
