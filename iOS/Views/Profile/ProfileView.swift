//
//  ProfileView.swift
//  Account, saved meal plans, daily goals, and appearance.
//
import SwiftUI

struct ProfileView: View {
    @Environment(Backend.self) private var backend
    @Environment(\.palette) private var palette

    @AppStorage(AppStorageKey.calorieGoal) private var calorieGoal = GoalDefaults.calories
    @AppStorage(AppStorageKey.proteinGoal) private var proteinGoal = GoalDefaults.protein
    @AppStorage(AppStorageKey.carbGoal) private var carbGoal = GoalDefaults.carbs
    @AppStorage(AppStorageKey.fatGoal) private var fatGoal = GoalDefaults.fat
    @AppStorage(AppStorageKey.hideCalories) private var hideCalories = false
    @AppStorage(AppStorageKey.useDarkMode) private var useDarkMode = false

    @State private var username = ""
    @State private var password = ""
    @State private var authError: String?
    @State private var isAuthenticating = false
    @State private var isAdjustingGoals = false
    @State private var plans: LoadState<[SavedMealPlan]> = .idle
    @State private var plansError: String?

    private var highProteinOn: Bool {
        calorieGoal == 2200 && proteinGoal == 160 && carbGoal == 220 && fatGoal == 65
    }

    private var balanceOn: Bool {
        calorieGoal == 2200 && proteinGoal == 120 && carbGoal == 270 && fatGoal == 70
    }

    var body: some View {
        NavigationStack {
            BrandedPage {
                ScrollView {
                    VStack(alignment: .leading, spacing: 28) {
                        Text("Profile")
                            .font(.campusPageTitle)

                        presetsSection
                        goalsSection
                        displaySection
                        accountSection

                        if backend.session != nil {
                            plansSection
                        }

                        Text("Nutrition values for dining hall dishes are estimates. Goals are starting points, not medical advice. Goals and appearance stay on this device.")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    .padding(.horizontal, 20)
                    .padding(.top, 18)
                    .padding(.bottom, 32)
                }
                .scrollDismissesKeyboard(.interactively)
                .refreshable { await loadPlans() }
            }
            .onAppear { Task { await loadPlans() } }
            .onChange(of: backend.session?.userId) { _, _ in
                Task { await loadPlans() }
            }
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

    private var presetsSection: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Quick Presets")
                .font(.campusSection)
            CheckRow(title: "High Protein", isOn: highProteinOn) {
                applyPreset(calories: 2200, protein: 160, carbs: 220, fat: 65)
            }
            CheckRow(title: "Balance", isOn: balanceOn) {
                applyPreset(calories: 2200, protein: 120, carbs: 270, fat: 70)
            }
        }
    }

    private var goalsSection: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text("Daily Goals")
                    .font(.campusSection)
                Spacer()
                Button(isAdjustingGoals ? "Done" : "Adjust Daily Goals") {
                    isAdjustingGoals.toggle()
                }
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(palette.brand)
                .buttonStyle(.plain)
            }

            if isAdjustingGoals {
                VStack(alignment: .leading, spacing: 8) {
                    goalStepper("Protein", value: $proteinGoal, range: 20...400, step: 5, unit: "g")
                    goalStepper("Carbs", value: $carbGoal, range: 20...600, step: 5, unit: "g")
                    goalStepper("Fat", value: $fatGoal, range: 10...250, step: 5, unit: "g")
                    if !hideCalories {
                        goalStepper("Calories", value: $calorieGoal, range: 1000...5000, step: 50, unit: "kcal")
                    }
                }
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Protein: \(proteinGoal) g")
                    Text("Carbs: \(carbGoal) g")
                    Text("Fat: \(fatGoal) g")
                    if !hideCalories {
                        Text("Calories: \(calorieGoal) kcal")
                    }
                }
                .font(.body)
                .foregroundStyle(.primary)
            }
        }
    }

    private var displaySection: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Display")
                .font(.campusSection)
            CheckRow(
                title: "Hide Calories",
                subtitle: "Show only protein, carbs, and fat throughout the app",
                isOn: hideCalories
            ) {
                hideCalories.toggle()
            }
            VStack(alignment: .leading, spacing: 10) {
                Text("Appearance")
                    .font(.body)
                Text("Light or dark, using the same layout and nutrition colors.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                CampusSegmentedControl(
                    options: [false, true],
                    selection: $useDarkMode,
                    title: { $0 ? "Dark" : "Light" },
                    kind: .meal
                )
            }
        }
    }

    @ViewBuilder
    private var accountSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Account")
                .font(.campusSection)
            if let session = backend.session {
                Text(session.username)
                    .font(.title3.bold())
                Button {
                    Task { await backend.logout() }
                } label: {
                    Text("Log out")
                        .font(.headline)
                        .foregroundStyle(palette.brand)
                }
                .buttonStyle(.plain)
            } else {
                styledField("Username", text: $username, secure: false)
                styledField("Password", text: $password, secure: true)
                if let authError {
                    Text(authError)
                        .font(.footnote)
                        .foregroundStyle(.red)
                }
                CampusPrimaryButton(title: isAuthenticating ? "Please wait…" : "Log in", isEnabled: !isAuthenticating) {
                    Task { await submit(register: false) }
                }
                Button {
                    Task { await submit(register: true) }
                } label: {
                    Text("Create account")
                        .font(.headline)
                        .foregroundStyle(palette.brand)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 16)
                        .background(Capsule().stroke(palette.brand, lineWidth: 1.5))
                }
                .buttonStyle(.plain)
                .disabled(isAuthenticating)
            }
        }
    }

    @ViewBuilder
    private var plansSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Saved meals")
                .font(.campusSection)
            switch plans {
            case .idle, .loading:
                ProgressView()
                    .frame(maxWidth: .infinity, alignment: .leading)
            case .failed(let message):
                Text(message)
                    .foregroundStyle(.secondary)
                Button("Try again") { Task { await loadPlans() } }
                    .foregroundStyle(palette.brand)
            case .loaded(let list) where list.isEmpty:
                Text("No saved meals yet.")
                    .foregroundStyle(.secondary)
            case .loaded(let list):
                ForEach(list) { plan in
                    savedMealCard(plan)
                }
            }
        }
    }

    private func savedMealCard(_ plan: SavedMealPlan) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(plan.name).font(.headline)
                    Text(plan.date)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button(role: .destructive) {
                    Task { await deletePlan(plan) }
                } label: {
                    Image(systemName: "trash")
                        .foregroundStyle(.secondary)
                        .frame(width: 32, height: 32)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Delete \(plan.name)")
            }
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
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    private func styledField(_ title: String, text: Binding<String>, secure: Bool) -> some View {
        Group {
            if secure {
                SecureField(title, text: text)
                    .textContentType(.password)
            } else {
                TextField(title, text: text)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .textContentType(.username)
            }
        }
        .textFieldStyle(.plain)
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(palette.searchField, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }

    private func goalStepper(_ title: String, value: Binding<Int>, range: ClosedRange<Int>, step: Int, unit: String) -> some View {
        Stepper(value: value, in: range, step: step) {
            Text("\(title): \(value.wrappedValue) \(unit)")
                .font(.body)
                .foregroundStyle(.primary)
        }
        .tint(palette.brand)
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

    private func deletePlan(_ plan: SavedMealPlan) async {
        guard case .loaded(let list) = plans, let index = list.firstIndex(where: { $0.id == plan.id }) else { return }
        await deletePlans(at: IndexSet(integer: index))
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

private struct CheckRow: View {
    let title: String
    var subtitle: String?
    let isOn: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(title)
                        .font(.body)
                        .foregroundStyle(.primary)
                    if let subtitle {
                        Text(subtitle)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                            .multilineTextAlignment(.leading)
                    }
                }
                Spacer(minLength: 12)
                CampusCheckbox(isOn: isOn)
            }
            .contentShape(Rectangle())
            .padding(.vertical, 4)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityValue(isOn ? "On" : "Off")
    }
}
