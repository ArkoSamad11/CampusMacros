//
//  ToastCenter.swift
//  Short confirmation shown over the tab bar, matching the dish prototype.
//
import Observation
import SwiftUI
import UIKit

@Observable
@MainActor
final class ToastCenter {
    var message: String?
    private var dismissTask: Task<Void, Never>?

    func show(_ message: String) {
        dismissTask?.cancel()
        self.message = message
        UIAccessibility.post(notification: .announcement, argument: message)
        dismissTask = Task {
            try? await Task.sleep(for: .seconds(2.4))
            guard !Task.isCancelled else { return }
            self.message = nil
        }
    }

    func dismiss() {
        dismissTask?.cancel()
        message = nil
    }
}

struct ToastBanner: View {
    let message: String
    @Environment(\.palette) private var palette

    var body: some View {
        Text(message)
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(palette.toastText)
            .multilineTextAlignment(.leading)
            .lineLimit(2)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .padding(.vertical, 14)
            .background(palette.toastBackground, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            .accessibilityAddTraits(.isStaticText)
    }
}
