
//
//  HallListView.swift
//  Tab 2, screen 1: list of dining halls. Tap one to push its menu.
//

import SwiftUI

struct HallListView: View {
    @State private var viewModel = HallListViewModel()

    var body: some View {
        NavigationStack {
            LoadStateView(
                state: viewModel.state,
                retry: { Task { await viewModel.load() } }
            ) { halls in
                VStack(spacing: 0) {

                    // Campus filter buttons
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 10) {
                            ForEach(viewModel.locations, id: \.self) { location in
                                let isSelected = viewModel.selectedLocations.contains(location)

                                Button {
                                    // Toggles this campus filter on or off.
                                    // Multiple selected campuses show halls from all selected campuses
                                    // No selected campuses means all dining halls are shown
                                    viewModel.toggleLocation(location)
                                } label: {
                                    Text(location.replacingOccurrences(
                                        of: " Campus",
                                        with: ""
                                    ))
                                    .font(.subheadline.weight(.semibold))
                                    .padding(.horizontal, 16)
                                    .padding(.vertical, 9)
                                    .background(
                                        isSelected
                                            ? Color.accentColor
                                            : Color(.secondarySystemBackground),
                                        in: Capsule()
                                    )
                                    .foregroundStyle(
                                        isSelected ? Color.white : Color.primary
                                    )
                                }
                                .buttonStyle(.plain)
                            }
                        }
                        .padding(.horizontal)
                        .padding(.vertical, 12)
                    }

                    // Display all halls when no filters are selected
                    // or only halls from the selected campuses.
                    let visible = viewModel.visibleHalls(from: halls)

                    if visible.isEmpty {
                        ContentUnavailableView(
                            "No dining halls",
                            systemImage: "fork.knife",
                            description: Text("Try selecting another campus.")
                        )
                    } else {
                        List(visible) { hall in
                            // Tapping a hall pushes its menu screen.
                            NavigationLink(value: hall) {
                                HallRow(hall: hall)
                            }
                        }
                        .listStyle(.plain)
                        .refreshable {
                            await viewModel.load(isRefresh: true)
                        }
                    }
                }
            }
            .navigationTitle("Dining Halls")
            .navigationDestination(for: DiningHall.self) {
                HallMenuView(hall: $0)
            }
            .task {
                await viewModel.load()
            }
        }
    }
}

private struct HallRow: View {
    let hall: DiningHall

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(hall.name)
                    .font(.headline)

                Spacer()

                Text(hall.openNow ? "Open" : "Closed")
                    .font(.caption.bold())
                    .foregroundStyle(hall.openNow ? .green : .secondary)
            }

            Text("\(hall.location) · \(hall.hoursSummary)")
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
    }
}
