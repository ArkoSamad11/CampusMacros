//
//  HomeViewModel.swift
//  Loads today's open menus, then asks the chatbot for a plate when the user is logged in.
//
import Foundation
import Observation

@Observable
@MainActor
final class HomeViewModel {
    private(set) var state: LoadState<[Dish]> = .idle
    private(set) var suggestion: LoadState<ChatResult> = .idle
    /// The last question typed into the assistant, shown above its reply.
    private(set) var question: String?

    private let service: any MenuService
    private var suggestionUserID: Int?

    init(service: (any MenuService)? = nil) {
        self.service = service ?? Services.menu
    }

    func load(isRefresh: Bool = false) async {
        if !isRefresh, case .loaded = state { return }
        if !isRefresh { state = .loading }

        do {
            let halls = try await service.fetchHalls()
            let meal = MealPeriod.current
            let open = halls.filter(\.openNow)
            let targets = open.isEmpty ? halls : open

            var dishes: [Dish] = []
            var seen = Set<Int>()
            var lastError: Error?
            for hall in targets {
                do {
                    let menu = try await service.fetchMenu(hallID: hall.id, meal: meal)
                    for dish in menu where seen.insert(dish.id).inserted {
                        dishes.append(dish)
                    }
                } catch {
                    if error.isCancellation { return }
                    lastError = error
                }
            }

            if dishes.isEmpty, let lastError {
                state = .failed(lastError.localizedDescription)
            } else {
                state = .loaded(dishes)
            }
        } catch {
            if error.isCancellation { return }
            state = .failed(error.localizedDescription)
        }
    }

    /// Writes a dish back after its nutrition arrives, so the recommendation shows the same numbers.
    func update(_ dish: Dish) {
        guard case .loaded(var dishes) = state else { return }
        guard let index = dishes.firstIndex(where: { $0.id == dish.id }) else { return }
        dishes[index] = dish
        state = .loaded(dishes)
    }

    /// One assistant reply per signed-in user until the user pulls to refresh.
    /// The calorie request stays inside the range the chatbot's meal tool accepts.
    func loadSuggestion(remaining: Macros, backend: Backend, isRefresh: Bool = false) async {
        guard let userID = backend.session?.userId else {
            suggestion = .idle
            suggestionUserID = nil
            return
        }
        if !isRefresh, suggestionUserID == userID, case .loaded = suggestion { return }

        let previous = suggestion
        suggestion = .loading
        // Splits what's left of the day across the meals left today.
        let meal = MealPeriod.current
        let mealsLeft = Double(meal.mealsLeftToday)
        let calories = min(5000, max(300, Int((remaining.calories / mealsLeft).rounded())))
        let protein = min(300, max(0, Int((remaining.protein / mealsLeft).rounded())))
        let message = "Suggest a \(meal.rawValue) close to \(calories) calories with at least \(protein) g protein from dining halls that are open now."

        do {
            suggestion = .loaded(try await backend.chat(message: message))
            suggestionUserID = userID
            question = nil
        } catch {
            if error.isCancellation {
                suggestion = previous
                return
            }
            suggestion = .failed(error.localizedDescription)
        }
    }

    /// Sends a question the user typed and shows the assistant's answer in place of the suggestion.
    func ask(_ message: String, backend: Backend) async {
        question = message
        suggestion = .loading
        do {
            suggestion = .loaded(try await backend.chat(message: message))
            suggestionUserID = backend.session?.userId
        } catch {
            if error.isCancellation { return }
            suggestion = .failed(error.localizedDescription)
        }
    }
}
