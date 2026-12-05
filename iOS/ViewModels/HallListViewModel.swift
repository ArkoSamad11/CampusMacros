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
    func visibleHalls(from halls: [DiningHall]) -> [DiningHall] {
        if selectedLocations.isEmpty {
            return halls
        }
        return halls.filter { selectedLocations.contains($0.campusLabel) }
    }

    func toggleLocation(_ location: String) {
        if selectedLocations.contains(location) {
            selectedLocations.remove(location)
        } else {
            selectedLocations.insert(location)
        }
    }
}
