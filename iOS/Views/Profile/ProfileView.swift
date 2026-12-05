//
//  ProfileView.swift
//  Account, saved meal plans, and daily goals stored on this device.
//
import SwiftUI

struct ProfileView: View {
    @Environment(Backend.self) private var backend

    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false

    @State private var username = ""
    @State private var password = ""
    @State private var authError: String?
    @State private var isAuthenticating = false
    @State private var plans: LoadState<[SavedMealPlan]> = .idle
    @State private var plansError: String?

    var body: some View {
        NavigationStack {
            Form {
                accountSection

                if backend.session != nil {
                    plansSection
                }

                Section("Quick presets") {
                    Button("High protein") { applyPreset(calories: 2200, protein: 160, carbs: 220, fat: 65) }
                    Button("Balanced") { applyPreset(calories: 2200, protein: 120, carbs: 270, fat: 70) }
                }

                Section("Daily goals") {
                    Stepper("Protein: \(proteinGoal) g", value: $proteinGoal, in: 20...400, step: 5)
                    Stepper("Carbs: \(carbGoal) g", value: $carbGoal, in: 20...600, step: 5)
                    Stepper("Fat: \(fatGoal) g", value: $fatGoal, in: 10...250, step: 5)
                    Stepper("Calories: \(calorieGoal) kcal", value: $calorieGoal, in: 1000...5000, step: 50)
                }

                Section {
                    Toggle("Hide calories", isOn: $hideCalories)
                } header: {
                    Text("Display")
                } footer: {
                    Text("Show only protein, carbs, and fat throughout the app. Goals stay on this device.")
                }

                Section {
                    Text("Nutrition values for dining hall dishes are estimates. Goals are starting points, not medical advice.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Profile")
            .onAppear { Task { await loadPlans() } }
            .onChange(of: backend.session?.userId) { _, _ in
                Task { await loadPlans() }
            }
            .refreshable { await loadPlans() }
            .alert("Couldn't update meals", isPresented: Binding(
                get: { plansError != nil },
                set: { if !$0 { plansError = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(plansError ?? "")
            }
        }
    }

    @ViewBuilder
    private var accountSection: some View {
        Section("Account") {
            if let session = backend.session {
                Text(session.username)
                Button("Log out", role: .destructive) {
                    Task { await backend.logout() }
                }
            } else {
                TextField("Username", text: $username)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .textContentType(.username)
                SecureField("Password", text: $password)
                    .textContentType(.password)
                if let authError {
                    Text(authError)
                        .font(.footnote)
                        .foregroundStyle(.red)
                }
                Button("Log in") { Task { await submit(register: false) } }
                    .disabled(isAuthenticating)
                Button("Create account") { Task { await submit(register: true) } }
                    .disabled(isAuthenticating)
            }
        }
    }

    @ViewBuilder
    private var plansSection: some View {
        Section("Saved meals") {
            switch plans {
            case .idle, .loading:
                ProgressView()
            case .failed(let message):
                Text(message)
                    .foregroundStyle(.secondary)
                Button("Try again") { Task { await loadPlans() } }
            case .loaded(let list) where list.isEmpty:
                Text("No saved meals yet.")
                    .foregroundStyle(.secondary)
            case .loaded(let list):
                ForEach(list) { plan in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(plan.name).font(.headline)
                        Text(plan.date)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        ForEach(Array(plan.items.enumerated()), id: \.offset) { _, item in
                            VStack(alignment: .leading, spacing: 4) {
                                Text("\(portionLabel(item.servings)) \(item.name)")
                                    .font(.subheadline)
                                if let macros = item.macros {
                                    MacroChipRow(macros: macros)
                                } else {
                                    Text("Nutrition not available yet")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                            }
                        }
                        Text("Meal total")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        MacroChipRow(macros: plan.totals)
                    }
                    .padding(.vertical, 4)
                }
                .onDelete { offsets in
                    Task { await deletePlans(at: offsets) }
                }
            }
        }
    }

    private func submit(register: Bool) async {
        let name = username.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, (8...128).contains(password.count) else {
            authError = "Use a username and a password of 8 to 128 characters."
            return
        }
        isAuthenticating = true
        authError = nil
        do {
            if register {
                try await backend.register(username: name, password: password)
            } else {
                try await backend.login(username: name, password: password)
            }
            password = ""
        } catch {
            authError = error.localizedDescription
        }
        isAuthenticating = false
    }

    private func loadPlans() async {
        guard backend.session != nil else {
            plans = .idle
            return
        }
        if case .idle = plans { plans = .loading }
        do {
            plans = .loaded(try await backend.mealPlans())
        } catch {
            if error.isCancellation { return }
            if case .loaded = plans { return }
            plans = .failed(error.localizedDescription)
        }
    }

    private func deletePlans(at offsets: IndexSet) async {
        guard case .loaded(let list) = plans else { return }
        do {
            for index in offsets.sorted(by: >) {
                _ = try await backend.deleteMealPlan(id: list[index].id)
            }
            var updated = list
            updated.remove(atOffsets: offsets)
            plans = .loaded(updated)
        } catch {
            plansError = error.localizedDescription
            await loadPlans()
        }
    }

    private func applyPreset(calories: Int, protein: Int, carbs: Int, fat: Int) {
        calorieGoal = calories
        proteinGoal = protein
        carbGoal = carbs
        fatGoal = fat
    }
}
