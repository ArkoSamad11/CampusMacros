//
//  HallListView.swift
//  Tab 2, screen 1: search and list of dining halls. Tap one to push its menu.
//
import SwiftUI

struct HallListView: View {
    @Environment(\.palette) private var palette
    @State private var viewModel = HallListViewModel()
    @State private var query = ""

    var body: some View {
        NavigationStack {
            BrandedPage {
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        CampusSearchField(text: $query, placeholder: "Search for dining...")
                            .padding(.horizontal, 20)

                        HStack(alignment: .center) {
                            Text("Dining Halls")
                                .font(.campusPageTitle)
                            Spacer()
                            campusFilter
                        }
                        .padding(.horizontal, 20)

                        LoadStateView(
                            state: viewModel.state,
                            retry: { Task { await viewModel.load() } }
                        ) { halls in
                            hallList(viewModel.visibleHalls(from: halls, matching: query))
                        }
                    }
                    .padding(.top, 16)
                    .padding(.bottom, 24)
                }
                .scrollDismissesKeyboard(.interactively)
                .refreshable {
                    await viewModel.load(isRefresh: true)
                }
            }
            .navigationDestination(for: DiningHall.self) {
                HallMenuView(hall: $0)
            }
            .task {
                await viewModel.load()
            }
        }
    }

    private var campusFilter: some View {
        Menu {
            Button("All campuses") {
                viewModel.selectedLocations.removeAll()
            }
            ForEach(viewModel.locations, id: \.self) { location in
                Button {
                    viewModel.toggleLocation(location)
                } label: {
                    if viewModel.selectedLocations.contains(location) {
                        Label(location, systemImage: "checkmark")
                    } else {
                        Text(location)
                    }
                }
            }
        } label: {
            Image(systemName: viewModel.selectedLocations.isEmpty
                  ? "line.3.horizontal.decrease.circle"
                  : "line.3.horizontal.decrease.circle.fill")
                .font(.title3)
                .foregroundStyle(viewModel.selectedLocations.isEmpty ? Color.primary : palette.brand)
                .frame(width: 44, height: 44)
        }
        .accessibilityLabel("Filter campuses")
    }

    @ViewBuilder
    private func hallList(_ halls: [DiningHall]) -> some View {
        if halls.isEmpty {
            Text(query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                 ? "No dining halls for that campus."
                 : "No dining halls match that search.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .padding(.horizontal, 20)
                .padding(.top, 8)
        } else {
            VStack(spacing: 0) {
                ForEach(Array(halls.enumerated()), id: \.element.id) { index, hall in
                    NavigationLink(value: hall) {
                        HallRow(hall: hall)
                    }
                    .buttonStyle(.plain)
                    if index < halls.count - 1 {
                        Rectangle()
                            .fill(palette.hairline)
                            .frame(height: 0.5)
                            .padding(.leading, 20)
                    }
                }
            }
        }
    }
}

private struct HallRow: View {
    let hall: DiningHall
    @Environment(\.palette) private var palette

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 8) {
                    Text(hall.name)
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundStyle(.primary)
                    Circle()
                        .fill(hall.openNow ? palette.open : palette.closed)
                        .frame(width: 8, height: 8)
                        .accessibilityLabel(hall.openNow ? "Open" : "Closed")
                }
                Text("\(hall.campusLabel) · \(hall.hoursSummary)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            Image(systemName: "chevron.right")
                .font(.footnote.weight(.semibold))
                .foregroundStyle(.secondary.opacity(0.8))
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
        .contentShape(Rectangle())
    }
}
