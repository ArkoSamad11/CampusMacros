//
//  HallListViewModel.swift
//  Loads the list of dining halls for the Menus tab.
//
import Foundation
import Observation

@Observable
@MainActor
final class HallListViewModel {
    private(set) var state: LoadState<[DiningHall]> = .idle
    private let service: any MenuService
    var selectedLocations: Set<String> = []
    let locations = ["North Campus", "West Campus", "Central Campus"]

    init(service: (any MenuService)? = nil) {
        self.service = service ?? Services.menu
    }

    /// `isRefresh` = pull-to-refresh: keep showing the old list instead of a spinner.
    func load(isRefresh: Bool = false) async {
        // Don't refetch when returning from a detail screen.
        if !isRefresh, case .loaded = state { return }
        if !isRefresh { state = .loading }

        do {
            state = .loaded(try await service.fetchHalls())
        } catch {
            if error.isCancellation { return }
            state = .failed(error.localizedDescription)
        }
    }

    /// Every hall when no campus is selected, otherwise the halls on the selected campuses.
    /// A non-empty query also matches the hall name, campus, or location.
    func visibleHalls(from halls: [DiningHall], matching query: String = "") -> [DiningHall] {
        let base: [DiningHall]
        if selectedLocations.isEmpty {
            base = halls
        } else {
            base = halls.filter { selectedLocations.contains($0.campusLabel) }
        }
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return base }
        return base.filter { hall in
            hall.name.localizedCaseInsensitiveContains(trimmed)
                || hall.location.localizedCaseInsensitiveContains(trimmed)
                || hall.campusLabel.localizedCaseInsensitiveContains(trimmed)
        }
    }

    func toggleLocation(_ location: String) {
        if selectedLocations.contains(location) {
            selectedLocations.remove(location)
        } else {
            selectedLocations.insert(location)
        }
    }
}
