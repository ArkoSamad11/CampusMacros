//
//  CampusChrome.swift
//  Shared header, controls, and buttons used by the prototype screens.
//
import SwiftUI

struct BrandHeader: View {
    @Environment(\.palette) private var palette

    var body: some View {
        Text("Campus Macros")
            .font(.system(size: 26, weight: .bold))
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 20)
            .padding(.top, 8)
            .padding(.bottom, 18)
            .background(palette.brand.ignoresSafeArea(edges: .top))
            .accessibilityAddTraits(.isHeader)
    }
}

struct BrandedPage<Content: View>: View {
    @Environment(\.palette) private var palette
    @ViewBuilder var content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            BrandHeader()
            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(palette.background.ignoresSafeArea())
        .toolbar(.hidden, for: .navigationBar)
        .toolbarColorScheme(.dark, for: .navigationBar)
        .statusBarStyle(.lightContent)
    }
}

struct CampusSearchField: View {
    @Binding var text: String
    var placeholder: String
    @Environment(\.palette) private var palette

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass")
                .foregroundStyle(.secondary)
            TextField(placeholder, text: $text)
                .textFieldStyle(.plain)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .submitLabel(.search)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(palette.searchField, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

enum CampusSegmentKind {
    case meal
    case portion
}

struct CampusSegmentedControl<Option: Hashable>: View {
    let options: [Option]
    @Binding var selection: Option
    let title: (Option) -> String
    var kind: CampusSegmentKind = .meal

    @Environment(\.palette) private var palette
    @Namespace private var segmentNamespace

    private var track: Color {
        kind == .meal ? palette.mealTrack : palette.portionTrack
    }

    private var selectedFill: Color {
        kind == .meal ? palette.mealSelected : palette.portionSelected
    }

    var body: some View {
        HStack(spacing: 0) {
            ForEach(options, id: \.self) { option in
                let isSelected = option == selection
                Button {
                    withAnimation(.snappy(duration: 0.22)) {
                        selection = option
                    }
                } label: {
                    Text(title(option))
                        .font(.subheadline.weight(isSelected ? .semibold : .regular))
                        .foregroundStyle(Color.primary.opacity(isSelected ? 1 : 0.72))
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, kind == .portion ? 10 : 8)
                        .background {
                            if isSelected {
                                Capsule()
                                    .fill(selectedFill)
                                    .matchedGeometryEffect(id: "segment", in: segmentNamespace)
                            }
                        }
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(isSelected ? .isSelected : [])
            }
        }
        .padding(4)
        .background(track, in: Capsule())
    }
}

struct DetailTopBar<Trailing: View>: View {
    let title: String
    @ViewBuilder var trailing: () -> Trailing

    @Environment(\.dismiss) private var dismiss
    @Environment(\.palette) private var palette

    var body: some View {
        ZStack {
            Text(title)
                .font(.headline)
                .foregroundStyle(.primary)
                .lineLimit(1)
                .minimumScaleFactor(0.75)
                .padding(.horizontal, 56)
            HStack {
                Button {
                    dismiss()
                } label: {
                    Image(systemName: "chevron.left")
                        .font(.system(size: 15, weight: .bold))
                        .foregroundStyle(.white)
                        .frame(width: 36, height: 36)
                        .background(palette.brand, in: Circle())
                        .frame(width: 44, height: 44)
                }
                .buttonStyle(CampusPressStyle())
                .accessibilityLabel("Back")
                Spacer()
                trailing()
            }
        }
        .padding(.horizontal, 12)
        .padding(.top, 4)
    }
}

extension DetailTopBar where Trailing == EmptyView {
    init(title: String) {
        self.title = title
        self.trailing = { EmptyView() }
    }
}

struct CampusPrimaryButton: View {
    let title: String
    var isEnabled: Bool = true
    let action: () -> Void

    @Environment(\.palette) private var palette

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.headline)
                .foregroundStyle(.white)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 16)
                .background(palette.brand.opacity(isEnabled ? 1 : 0.4), in: Capsule())
        }
        .buttonStyle(CampusPressStyle())
        .disabled(!isEnabled)
    }
}

struct CampusCheckbox: View {
    let isOn: Bool
    @Environment(\.palette) private var palette

    var body: some View {
        RoundedRectangle(cornerRadius: 5, style: .continuous)
            .stroke(isOn ? palette.brand : Color.secondary.opacity(0.55), lineWidth: 1.5)
            .frame(width: 22, height: 22)
            .overlay {
                if isOn {
                    Image(systemName: "checkmark")
                        .font(.system(size: 12, weight: .bold))
                        .foregroundStyle(palette.brand)
                }
            }
            .accessibilityAddTraits(isOn ? .isSelected : [])
    }
}
