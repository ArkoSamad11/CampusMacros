//
//  SwipeBack.swift
//  Keeps the edge-swipe pop gesture working when the system back button is hidden.
//
import SwiftUI
import UIKit

extension View {
    func enableSwipeBack() -> some View {
        background(SwipeBackEnabler())
    }

    /// Light content keeps the clock readable on the coral header. Dark content is for light pages.
    func statusBarStyle(_ style: UIStatusBarStyle) -> some View {
        background(StatusBarStyleConfigurator(style: style))
    }
}

private enum StatusBarInstaller {
    static var style: UIStatusBarStyle = .default
    private static var installed: Set<ObjectIdentifier> = []

    /// SwiftUI hides the bar and then asks the child for its status bar style.
    /// Override both methods on the concrete navigation class so the coral header wins.
    static func install(on controller: UIViewController) {
        let cls: AnyClass = type(of: controller)
        let key = ObjectIdentifier(cls)
        guard !installed.contains(key) else { return }
        installed.insert(key)

        let styleBlock: @convention(block) (AnyObject) -> UIStatusBarStyle = { _ in
            StatusBarInstaller.style
        }
        class_replaceMethod(
            cls,
            #selector(getter: UIViewController.preferredStatusBarStyle),
            imp_implementationWithBlock(styleBlock),
            "q@:"
        )

        let childBlock: @convention(block) (AnyObject) -> UIViewController? = { _ in nil }
        class_replaceMethod(
            cls,
            #selector(getter: UIViewController.childForStatusBarStyle),
            imp_implementationWithBlock(childBlock),
            "@@:"
        )
    }
}

private struct StatusBarStyleConfigurator: UIViewControllerRepresentable {
    var style: UIStatusBarStyle

    func makeUIViewController(context: Context) -> Controller {
        let controller = Controller()
        controller.view.backgroundColor = .clear
        controller.view.isUserInteractionEnabled = false
        controller.style = style
        return controller
    }

    func updateUIViewController(_ controller: Controller, context: Context) {
        controller.style = style
        controller.apply()
    }

    final class Controller: UIViewController {
        var style: UIStatusBarStyle = .default

        override func viewDidAppear(_ animated: Bool) {
            super.viewDidAppear(animated)
            apply()
            DispatchQueue.main.async { [weak self] in self?.apply() }
        }

        /// Only the screen that is actually on top should change the status bar.
        func apply() {
            guard view.window != nil, isVisibleInHierarchy, isInTopController else { return }
            if let nav = navigationController {
                StatusBarInstaller.install(on: nav)
            }
            if let root = view.window?.rootViewController {
                StatusBarInstaller.install(on: root)
                StatusBarInstaller.style = style
                root.setNeedsStatusBarAppearanceUpdate()
            }
            navigationController?.setNeedsStatusBarAppearanceUpdate()
        }

        private var isVisibleInHierarchy: Bool {
            var current: UIView? = view
            while let candidate = current {
                if candidate.alpha < 0.01 || candidate.isHidden { return false }
                current = candidate.superview
            }
            return true
        }

        private var isInTopController: Bool {
            guard let nav = navigationController else { return true }
            var ancestor: UIViewController = self
            while let parent = ancestor.parent, !(parent is UINavigationController) {
                ancestor = parent
            }
            return nav.topViewController === ancestor || nav.visibleViewController === ancestor
        }
    }
}

private struct SwipeBackEnabler: UIViewControllerRepresentable {
    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIViewController(context: Context) -> UIViewController {
        let controller = UIViewController()
        controller.view.backgroundColor = .clear
        controller.view.isUserInteractionEnabled = false
        return controller
    }

    func updateUIViewController(_ controller: UIViewController, context: Context) {
        DispatchQueue.main.async {
            guard let nav = controller.navigationController, nav.viewControllers.count > 1 else { return }
            nav.interactivePopGestureRecognizer?.isEnabled = true
            nav.interactivePopGestureRecognizer?.delegate = context.coordinator
        }
    }

    static func dismantleUIViewController(_ controller: UIViewController, coordinator: Coordinator) {
        if controller.navigationController?.interactivePopGestureRecognizer?.delegate === coordinator {
            controller.navigationController?.interactivePopGestureRecognizer?.delegate = nil
        }
    }

    final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
            guard let view = gestureRecognizer.view else { return false }
            let chain = sequence(first: view as UIResponder, next: { $0.next })
            guard let nav = chain.first(where: { $0 is UINavigationController }) as? UINavigationController else {
                return false
            }
            return nav.viewControllers.count > 1
        }
    }
}
