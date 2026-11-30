import UIKit

final class MainTabBarController: UITabBarController, UITabBarControllerDelegate {

    // MARK: - Dependencies

    private let user: User
    private let historyService: HistoryService
    private let scanService: ScanService

    // MARK: - Liquid Glass Capsule Elements

    private let glassShadowContainer = UIView()
    private let glassCapsuleView = UIView()
    private let glassBlurView = UIVisualEffectView(effect: UIBlurEffect(style: .systemUltraThinMaterial))
    private let glassRefractionLayer = CAGradientLayer()
    private let activePillView = UIView()
    private let glassItemsStack = UIStackView()
    private var glassButtons: [GlassTabButton] = []
    private var hasPlacedInitialPill = false

    override var selectedIndex: Int {
        didSet {
            updateActivePillPosition(animated: hasPlacedInitialPill)
        }
    }

    // MARK: - Initialization

    init(
        user: User,
        historyService: HistoryService = HistoryService(),
        scanService: ScanService = ScanService()
    ) {
        self.user = user
        self.historyService = historyService
        self.scanService = scanService
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("MainTabBarController chỉ được khởi tạo bằng code.")
    }

    deinit { NotificationCenter.default.removeObserver(self) }

    @objc private func reduceTransparencyChanged() {
        updateGlassColors()
    }

    @objc private func languageChanged() {
        let selected = selectedIndex
        let currentScan = (viewControllers?[1] as? UINavigationController)?.viewControllers.first as? ScanViewController
        configureTabs(previousScan: currentScan)
        selectedIndex = selected
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        configureAppearance()
        configureTabs()
        setupLiquidGlassCapsule()
        delegate = self
        registerForTraitChanges([UITraitUserInterfaceStyle.self]) { (controller: MainTabBarController, _) in
            controller.updateGlassColors()
        }
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(reduceTransparencyChanged),
            name: UIAccessibility.reduceTransparencyStatusDidChangeNotification,
            object: nil
        )
        NotificationCenter.default.addObserver(self, selector: #selector(languageChanged), name: L10n.didChange, object: nil)
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        layoutLiquidGlassCapsule(animated: false)
        tabBar.subviews.forEach { $0.isHidden = true }
        hasPlacedInitialPill = true
    }
}

// MARK: - Setup UI

private extension MainTabBarController {

    func configureAppearance() {
        view.backgroundColor = AppTheme.pageBackgroundColor
        tabBar.isTranslucent = true
        tabBar.backgroundColor = .clear
        tabBar.clipsToBounds = false
        tabBar.isUserInteractionEnabled = false
        tabBar.accessibilityElementsHidden = true
        tabBar.barTintColor = .clear
        tabBar.backgroundImage = UIImage()
        tabBar.shadowImage = UIImage()
        tabBar.tintColor = AppTheme.titleColor
        tabBar.unselectedItemTintColor = AppTheme.titleColor.withAlphaComponent(0.72)

        // Make the default full-width UITabBar background 100% invisible so only our
        // floating Liquid Glass capsule is visible and content shows behind and around it.
        let appearance = UITabBarAppearance()
        appearance.configureWithTransparentBackground()
        appearance.backgroundEffect = nil
        appearance.backgroundColor = .clear
        appearance.shadowColor = .clear

        let itemAppearances = [
            appearance.stackedLayoutAppearance,
            appearance.inlineLayoutAppearance,
            appearance.compactInlineLayoutAppearance
        ]
        for item in itemAppearances {
            item.selected.iconColor = AppTheme.titleColor
            item.selected.titleTextAttributes = [
                .foregroundColor: AppTheme.titleColor,
                .font: UIFont.systemFont(ofSize: 10.5, weight: .bold)
            ]
            item.normal.iconColor = AppTheme.titleColor.withAlphaComponent(0.72)
            item.normal.titleTextAttributes = [
                .foregroundColor: AppTheme.titleColor.withAlphaComponent(0.72),
                .font: UIFont.systemFont(ofSize: 10.5, weight: .medium)
            ]
        }

        tabBar.standardAppearance = appearance
        if #available(iOS 15.0, *) {
            tabBar.scrollEdgeAppearance = appearance
        }
    }

    func setupLiquidGlassCapsule() {
        glassShadowContainer.isUserInteractionEnabled = true
        glassShadowContainer.backgroundColor = .clear
        glassShadowContainer.layer.shadowColor = UIColor.black.cgColor
        glassShadowContainer.layer.shadowOpacity = 0.12
        glassShadowContainer.layer.shadowRadius = 16
        glassShadowContainer.layer.shadowOffset = CGSize(width: 0, height: 7)

        glassCapsuleView.isUserInteractionEnabled = true
        glassCapsuleView.backgroundColor = .clear
        glassCapsuleView.clipsToBounds = true
        glassCapsuleView.layer.cornerCurve = .continuous
        glassCapsuleView.layer.borderWidth = 1.2

        // Keep the material translucent so content remains visible behind the capsule.
        glassBlurView.isUserInteractionEnabled = false
        glassCapsuleView.addSubview(glassBlurView)

        glassRefractionLayer.startPoint = CGPoint(x: 0.5, y: 0.0)
        glassRefractionLayer.endPoint = CGPoint(x: 0.5, y: 1.0)
        glassRefractionLayer.locations = [0.0, 0.46, 0.84, 1.0]
        glassCapsuleView.layer.addSublayer(glassRefractionLayer)

        activePillView.isUserInteractionEnabled = false
        activePillView.layer.cornerCurve = .continuous
        activePillView.layer.borderWidth = 0.8
        glassCapsuleView.addSubview(activePillView)

        glassItemsStack.axis = .horizontal
        glassItemsStack.alignment = .fill
        glassItemsStack.distribution = .fillEqually
        glassCapsuleView.addSubview(glassItemsStack)

        glassShadowContainer.addSubview(glassCapsuleView)
        view.addSubview(glassShadowContainer)

        updateGlassColors()
    }

    func updateGlassColors() {
        let isDark = traitCollection.userInterfaceStyle == .dark
        CATransaction.begin()
        CATransaction.setDisableActions(true)

        if UIAccessibility.isReduceTransparencyEnabled {
            glassBlurView.alpha = 0
            let surface = isDark ? UIColor(red: 0.10, green: 0.18, blue: 0.16, alpha: 1) : UIColor.white
            glassRefractionLayer.colors = [surface.cgColor, surface.cgColor, surface.cgColor, surface.cgColor]
            glassCapsuleView.layer.borderColor = AppTheme.borderColor.cgColor
            activePillView.backgroundColor = isDark ? AppTheme.softColor : AppTheme.surfaceMutedColor
            activePillView.layer.borderColor = AppTheme.borderColor.cgColor
        } else if isDark {
            glassBlurView.alpha = 0.72
            glassRefractionLayer.colors = [
                UIColor.white.withAlphaComponent(0.22).cgColor,
                UIColor(red: 0.08, green: 0.22, blue: 0.19, alpha: 0.16).cgColor,
                UIColor(red: 0.04, green: 0.12, blue: 0.10, alpha: 0.08).cgColor,
                AppTheme.mintColor.withAlphaComponent(0.13).cgColor
            ]
            glassCapsuleView.layer.borderColor = UIColor.white.withAlphaComponent(0.38).cgColor
            activePillView.backgroundColor = UIColor.white.withAlphaComponent(0.15)
            activePillView.layer.borderColor = UIColor.white.withAlphaComponent(0.28).cgColor
        } else {
            // A light reflection on top and a clear center preserve the content underneath.
            glassBlurView.alpha = 0.68
            glassRefractionLayer.colors = [
                UIColor.white.withAlphaComponent(0.46).cgColor,
                UIColor.white.withAlphaComponent(0.22).cgColor,
                UIColor.white.withAlphaComponent(0.08).cgColor,
                UIColor.white.withAlphaComponent(0.25).cgColor
            ]
            glassCapsuleView.layer.borderColor = UIColor.white.withAlphaComponent(0.82).cgColor
            activePillView.backgroundColor = UIColor.white.withAlphaComponent(0.25)
            activePillView.layer.borderColor = UIColor.white.withAlphaComponent(0.44).cgColor
        }

        for (index, button) in glassButtons.enumerated() {
            button.updateAppearance(isSelected: index == selectedIndex, isDark: isDark)
        }
        CATransaction.commit()
    }

    func layoutLiquidGlassCapsule(animated: Bool) {
        let controls = tabBar.subviews
            .filter { $0 is UIControl }
            .sorted { $0.frame.minX < $1.frame.minX }

        let horizontalInset: CGFloat = 16
        let capsuleWidth = max(0, tabBar.bounds.width - horizontalInset * 2)
        let controlFrames = controls.map(\.frame)
        let controlsMinY = controlFrames.map(\.minY).min() ?? 2
        let controlsMaxY = controlFrames.map(\.maxY).max() ?? 52
        let controlsMidY = (controlsMinY + controlsMaxY) / 2
        let capsuleHeight: CGFloat = 60
        let capsuleY = max(-4, controlsMidY - capsuleHeight / 2)

        let capsuleFrame = CGRect(
            x: horizontalInset,
            y: capsuleY,
            width: capsuleWidth,
            height: capsuleHeight
        )

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        glassShadowContainer.frame = tabBar.convert(capsuleFrame, to: view)
        glassCapsuleView.frame = glassShadowContainer.bounds
        let glassCornerRadius: CGFloat = 16
        glassCapsuleView.layer.cornerRadius = glassCornerRadius
        glassShadowContainer.layer.shadowPath = UIBezierPath(
            roundedRect: glassCapsuleView.bounds,
            cornerRadius: glassCornerRadius
        ).cgPath
        glassBlurView.frame = glassCapsuleView.bounds
        glassRefractionLayer.frame = glassCapsuleView.bounds
        glassRefractionLayer.cornerRadius = glassCornerRadius
        glassItemsStack.frame = glassCapsuleView.bounds
        view.bringSubviewToFront(glassShadowContainer)
        CATransaction.commit()

        updateActivePillPosition(animated: animated)
    }

    func updateActivePillPosition(animated: Bool) {
        guard glassButtons.indices.contains(selectedIndex), glassCapsuleView.bounds.width > 0 else { return }
        let itemWidth = glassCapsuleView.bounds.width / CGFloat(glassButtons.count)
        let pillWidth = max(58, min(itemWidth + 4, 86))
        let pillHeight: CGFloat = 50
        let pillFrame = CGRect(
            x: (CGFloat(selectedIndex) + 0.5) * itemWidth - pillWidth / 2,
            y: (glassCapsuleView.bounds.height - pillHeight) / 2,
            width: pillWidth,
            height: pillHeight
        )

        let isDark = traitCollection.userInterfaceStyle == .dark
        for (index, button) in glassButtons.enumerated() {
            button.updateAppearance(isSelected: index == selectedIndex, isDark: isDark)
        }

        let applyFrames = {
            self.activePillView.frame = pillFrame
            self.activePillView.layer.cornerRadius = 10
        }

        if animated && !UIAccessibility.isReduceMotionEnabled {
            UIView.animate(
                withDuration: 0.42,
                delay: 0,
                usingSpringWithDamping: 0.74,
                initialSpringVelocity: 0.45,
                options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState],
                animations: applyFrames
            )
        } else {
            applyFrames()
        }
    }

    func configureGlassItems() {
        glassItemsStack.arrangedSubviews.forEach {
            glassItemsStack.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        glassButtons = (viewControllers ?? []).enumerated().map { index, controller in
            let button = GlassTabButton(item: controller.tabBarItem, index: index)
            button.addAction(UIAction { [weak self] _ in self?.selectGlassTab(at: index) }, for: .touchUpInside)
            glassItemsStack.addArrangedSubview(button)
            return button
        }
        updateActivePillPosition(animated: false)
    }

    func selectGlassTab(at index: Int) {
        guard viewControllers?.indices.contains(index) == true else { return }
        selectedIndex = index
        animateSelectedTab(viewControllers?[index])
        animateTabBarItemBounce(at: index)
        UISelectionFeedbackGenerator().selectionChanged()
    }

    func configureTabs(previousScan: ScanViewController? = nil) {
        let overviewViewController = OverviewViewController(
            user: user,
            historyService: historyService
        )
        overviewViewController.onStartScan = { [weak self] in
            guard let self else { return }
            selectedIndex = 1
            (viewControllers?[1] as? UINavigationController)?.popToRootViewController(animated: false)
            animateSelectedTab(viewControllers?[1])
        }

        let scanViewController = previousScan?.isBusy == true ? previousScan! : ScanViewController(scanService: scanService)
        if scanViewController !== previousScan { previousScan?.transferDraft(to: scanViewController) }
        overviewViewController.onSelectScanMode = { [weak self, weak scanViewController] kind in
            guard let self else { return }
            scanViewController?.selectInputKind(kind)
            selectedIndex = 1
            (viewControllers?[1] as? UINavigationController)?.popToRootViewController(animated: false)
            animateSelectedTab(viewControllers?[1])
        }
        let historyViewController = HistoryViewController(historyService: historyService)
        let accountViewController = AccountViewController(user: user)
        let adminViewController = AdminViewController()

        viewControllers = [
            makeNavigationController(
                root: overviewViewController,
                title: L10n.text("Tổng quan"),
                imageName: "shield.checkered"
            ),
            (previousScan?.isBusy == true ? previousScan!.navigationController! : makeNavigationController(
                root: scanViewController,
                title: L10n.text("Kiểm tra"),
                imageName: "viewfinder"
            )),
            makeNavigationController(
                root: historyViewController,
                title: L10n.text("Lịch sử"),
                imageName: "clock.arrow.circlepath"
            ),
            makeNavigationController(
                root: accountViewController,
                title: L10n.text("Cá nhân"),
                imageName: "person.crop.circle"
            ),
            makeNavigationController(
                root: adminViewController,
                title: "Admin",
                imageName: "rectangle.portrait.and.arrow.right"
            )
        ]
        configureGlassItems()
    }

    func makeNavigationController(
        root: UIViewController,
        title: String,
        imageName: String
    ) -> UINavigationController {
        root.edgesForExtendedLayout = .all
        root.extendedLayoutIncludesOpaqueBars = true
        let navigationController = UINavigationController(rootViewController: root)
        navigationController.edgesForExtendedLayout = .all
        navigationController.extendedLayoutIncludesOpaqueBars = true
        navigationController.tabBarItem = UITabBarItem(
            title: title,
            image: UIImage(systemName: imageName),
            selectedImage: UIImage(systemName: imageName + ".fill") ?? UIImage(systemName: imageName)
        )

        let appearance = UINavigationBarAppearance()
        appearance.configureWithTransparentBackground()
        appearance.backgroundEffect = UIBlurEffect(style: .systemUltraThinMaterial)
        appearance.backgroundColor = AppTheme.pageBackgroundColor.withAlphaComponent(0.32)
        appearance.shadowColor = .clear
        appearance.titleTextAttributes = [.foregroundColor: AppTheme.titleColor, .font: UIFont.systemFont(ofSize: 17, weight: .semibold)]
        appearance.largeTitleTextAttributes = [.foregroundColor: AppTheme.titleColor, .font: UIFont.systemFont(ofSize: 30, weight: .bold)]
        navigationController.navigationBar.standardAppearance = appearance
        navigationController.navigationBar.scrollEdgeAppearance = appearance
        navigationController.navigationBar.tintColor = AppTheme.primaryColor
        navigationController.navigationBar.prefersLargeTitles = true
        return navigationController
    }
}

// MARK: - Tab Bar Animation

extension MainTabBarController {

    func tabBarController(
        _ tabBarController: UITabBarController,
        didSelect viewController: UIViewController
    ) {
        updateActivePillPosition(animated: true)
        animateSelectedTab(viewController)
        animateTabBarItemBounce(at: tabBarController.selectedIndex)
        UISelectionFeedbackGenerator().selectionChanged()
    }

    func animateSelectedTab(_ viewController: UIViewController?) {
        guard let selectedView = viewController?.view,
              !UIAccessibility.isReduceMotionEnabled else { return }

        selectedView.alpha = 0.88
        selectedView.transform = CGAffineTransform(translationX: 0, y: 6)

        UIView.animate(
            withDuration: 0.36,
            delay: 0,
            usingSpringWithDamping: 0.84,
            initialSpringVelocity: 0.3,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            selectedView.alpha = 1
            selectedView.transform = .identity
        }
    }

    private func animateTabBarItemBounce(at index: Int) {
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        guard glassButtons.indices.contains(index) else { return }
        let targetView = glassButtons[index]

        let bounce = CAKeyframeAnimation(keyPath: "transform.scale")
        bounce.values = [1.0, 1.16, 0.94, 1.03, 1.0]
        bounce.keyTimes = [0.0, 0.3, 0.6, 0.82, 1.0]
        bounce.duration = 0.38
        bounce.timingFunction = CAMediaTimingFunction(name: .easeOut)
        targetView.layer.add(bounce, forKey: "tabItemBounce")
    }
}

private final class GlassTabButton: UIControl {
    private let iconView = UIImageView()
    private let caption = UILabel()
    private let regularImage: UIImage?
    private let selectedImage: UIImage?

    init(item: UITabBarItem, index: Int) {
        regularImage = item.image
        selectedImage = item.selectedImage ?? item.image
        super.init(frame: .zero)

        iconView.contentMode = .scaleAspectFit
        iconView.preferredSymbolConfiguration = UIImage.SymbolConfiguration(pointSize: 22, weight: .regular)
        caption.text = item.title
        caption.textAlignment = .center
        caption.adjustsFontSizeToFitWidth = true
        caption.minimumScaleFactor = 0.85
        let content = UIStackView(arrangedSubviews: [iconView, caption])
        content.axis = .vertical
        content.alignment = .center
        content.spacing = 3
        content.isUserInteractionEnabled = false
        content.translatesAutoresizingMaskIntoConstraints = false
        addSubview(content)
        NSLayoutConstraint.activate([
            iconView.widthAnchor.constraint(equalToConstant: 25),
            iconView.heightAnchor.constraint(equalToConstant: 25),
            content.centerXAnchor.constraint(equalTo: centerXAnchor),
            content.centerYAnchor.constraint(equalTo: centerYAnchor),
            content.leadingAnchor.constraint(greaterThanOrEqualTo: leadingAnchor, constant: 2),
            content.trailingAnchor.constraint(lessThanOrEqualTo: trailingAnchor, constant: -2)
        ])
        isAccessibilityElement = true
        accessibilityLabel = item.title
        accessibilityIdentifier = "main.tab.\(index)"
    }

    required init?(coder: NSCoder) {
        fatalError("GlassTabButton chỉ được khởi tạo bằng code.")
    }

    override var isHighlighted: Bool {
        didSet { alpha = isHighlighted ? 0.68 : 1 }
    }

    func updateAppearance(isSelected: Bool, isDark: Bool) {
        let foreground = isDark ? UIColor.white : AppTheme.titleColor
        let color = foreground.withAlphaComponent(isSelected ? 1 : 0.82)
        iconView.image = (isSelected ? selectedImage : regularImage)?.withRenderingMode(.alwaysTemplate)
        iconView.tintColor = color
        caption.textColor = color
        caption.font = .systemFont(ofSize: 10.5, weight: isSelected ? .semibold : .medium)
        accessibilityTraits = isSelected ? [.button, .selected] : .button
    }
}
