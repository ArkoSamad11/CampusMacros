//
//  RootTabView.swift
//  Custom tab bar. Each tab keeps its own NavigationStack so its history stays put.
//
import SwiftUI

enum AppTab: Hashable, CaseIterable {
    case home, menus, plate, profile

    var title: String {
        switch self {
        case .home: "Home"
        case .menus: "Menus"
        case .plate: "Plate"
        case .profile: "Profile"
        }
    }

    var icon: String {
        switch self {
        case .home: "house"
        case .menus: "list.bullet.rectangle"
        case .plate: "circle"
        case .profile: "person"
        }
    }

    var selectedIcon: String {
        switch self {
        case .home: "house.fill"
        case .menus: "list.bullet.rectangle.fill"
        case .plate: "circle"
        case .profile: "person.fill"
        }
    }
}

struct RootTabView: View {
    @AppStorage(AppStorageKey.useDarkMode) private var useDarkMode = false
    @State private var tab: AppTab = .home
    @State private var visited: Set<AppTab> = [.home]
    @State private var toast = ToastCenter()

    private var palette: CampusPalette { useDarkMode ? .dark : .light }

    var body: some View {
        VStack(spacing: 0) {
            ZStack {
                tabRoot(.home) { HomeView() }
                tabRoot(.menus) { HallListView() }
                tabRoot(.plate) { PlateView() }
                tabRoot(.profile) { ProfileView() }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            CampusTabBar(selection: tab) { newTab in
                visited.insert(newTab)
                tab = newTab
            }
        }
        .background(palette.background.ignoresSafeArea())
        .overlay(alignment: .bottom) {
            if let message = toast.message {
                ToastBanner(message: message)
                    .padding(.horizontal, 12)
                    .padding(.bottom, 8)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                    .onTapGesture { toast.dismiss() }
            }
        }
        .animation(.spring(duration: 0.34), value: toast.message)
        .animation(.easeInOut(duration: 0.25), value: useDarkMode)
        .environment(\.palette, palette)
        .environment(toast)
        .preferredColorScheme(useDarkMode ? .dark : .light)
        .tint(palette.brand)
    }

    @ViewBuilder
    private func tabRoot<Content: View>(_ value: AppTab, @ViewBuilder content: () -> Content) -> some View {
        if visited.contains(value) {
            content()
                .opacity(tab == value ? 1 : 0)
                .allowsHitTesting(tab == value)
                .accessibilityHidden(tab != value)
                .zIndex(tab == value ? 1 : 0)
        }
    }
}

private struct CampusTabBar: View {
    let selection: AppTab
    let onSelect: (AppTab) -> Void

    @Environment(\.palette) private var palette

    var body: some View {
        HStack(spacing: 0) {
            ForEach(AppTab.allCases, id: \.self) { item in
                let isSelected = item == selection
                Button {
                    onSelect(item)
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: isSelected ? item.selectedIcon : item.icon)
                            .font(.system(size: 20, weight: isSelected ? .semibold : .regular))
                        Text(item.title)
                            .font(.system(size: 10, weight: isSelected ? .semibold : .medium))
                    }
                    .foregroundStyle(isSelected ? palette.tabSelected : palette.tabUnselected)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 8)
                    .padding(.bottom, 4)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(isSelected ? .isSelected : [])
            }
        }
        .background {
            palette.tabBar
                .ignoresSafeArea(edges: .bottom)
                .overlay(alignment: .top) {
                    Rectangle()
                        .fill(palette.hairline)
                        .frame(height: 0.5)
                }
        }
    }
}
