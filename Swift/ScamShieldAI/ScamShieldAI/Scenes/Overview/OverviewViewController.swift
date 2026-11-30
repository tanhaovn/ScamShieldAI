import UIKit

final class OverviewViewController: UIViewController {

    // MARK: - Constants

    private enum Layout {
        static let horizontalPadding: CGFloat = 18
        static let sectionSpacing: CGFloat = 20
        static let tabBarClearance: CGFloat = 108
    }

    // MARK: - Dependencies

    private let user: User
    private let historyService: HistoryService

    // MARK: - Properties

    private let greetingName = UILabel()
    private var adaptiveRows: [UIStackView] = []
    private weak var heroHeader: UIStackView?
    var onStartScan: (() -> Void)?
    var onSelectScanMode: ((ScanInputKind) -> Void)?
    private var loadTask: Task<Void, Never>?
    private var hasAnimatedEntrance = false

    // MARK: - UI Components

    private let scrollView: UIScrollView = {
        let view = UIScrollView()
        view.alwaysBounceVertical = true
        view.refreshControl = UIRefreshControl()
        view.showsVerticalScrollIndicator = false
        view.translatesAutoresizingMaskIntoConstraints = false
        return view
    }()
    private let contentStack = UIStackView()
    private let totalStat = OverviewStatView(title: L10n.text("Tổng lượt phân tích"), systemImageName: "viewfinder")
    private let safeStat = OverviewStatView(title: L10n.text("Kết quả rủi ro thấp"), systemImageName: "checkmark.shield")
    private let suspiciousStat = OverviewStatView(title: L10n.text("Cần kiểm tra thêm"), systemImageName: "waveform.path.ecg")
    private let dangerStat = OverviewStatView(title: L10n.text("Cảnh báo nguy hiểm"), systemImageName: "exclamationmark.triangle")
    private let trendCard = RiskTrendCardView()
    private let distributionCard = RiskDistributionCardView()
    private let recentStack = UIStackView()
    private let statusLabel = UILabel()
    private let averageLabel = UILabel()
    private let recordsLabel = UILabel()
    private let safetyEyeView = HeroSafetyEyeView()
    private weak var liveDotView: UIView?

    // MARK: - Initialization

    init(user: User, historyService: HistoryService) {
        self.user = user
        self.historyService = historyService
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("OverviewViewController chỉ được khởi tạo bằng code.")
    }

    deinit {
        loadTask?.cancel()
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        setupUI()
        updateAdaptiveRows()
        registerForTraitChanges([UITraitPreferredContentSizeCategory.self]) { (controller: OverviewViewController, _: UITraitCollection) in
            controller.updateAdaptiveRows()
        }
        configureActions()
        loadHistory()
    }

    private func updateAdaptiveRows() {
        let largeText = traitCollection.preferredContentSizeCategory >= .extraExtraExtraLarge
        heroHeader?.axis = largeText ? .vertical : .horizontal
        heroHeader?.alignment = largeText ? .leading : .center
        adaptiveRows.forEach {
            $0.axis = largeText ? .vertical : .horizontal
            $0.distribution = largeText ? .fill : .fillEqually
        }
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        let savedName = AccountSession.shared.user?.fullName ?? UserDefaults.standard.string(forKey: "scamShield.displayName")
        if let name = savedName, !name.isEmpty {
            greetingName.text = L10n.choose("Xin chào, \(name)", "Hello, \(name)")
        } else {
            greetingName.text = L10n.choose("Xin chào bạn 👋", "Hello 👋")
        }
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        liveDotView?.startPulseDotAnimation()
        animateEntranceIfNeeded()
    }
}

// MARK: - Setup UI

private extension OverviewViewController {

    func setupUI() {
        navigationItem.title = "Scam Detector"
        navigationItem.largeTitleDisplayMode = .never
        navigationItem.backButtonDisplayMode = .minimal
        view.backgroundColor = AppTheme.pageBackgroundColor

        contentStack.axis = .vertical
        contentStack.spacing = Layout.sectionSpacing
        contentStack.translatesAutoresizingMaskIntoConstraints = false
        recentStack.axis = .vertical
        recentStack.spacing = 10
        statusLabel.font = .systemFont(ofSize: 14)
        statusLabel.textColor = AppTheme.secondaryTextColor
        statusLabel.textAlignment = .center
        statusLabel.numberOfLines = 0
        scrollView.contentInset.bottom = Layout.tabBarClearance
        scrollView.verticalScrollIndicatorInsets.bottom = Layout.tabBarClearance
        scrollView.refreshControl?.tintColor = AppTheme.primaryColor

        [
            makeProtectionCard(),
            makeQuickServicesSection(),
            makeSafetyStepsCard(),
            makeStatisticsSection(),
            makeAnalyticsSection(),
            makeRecentSection()
        ].forEach(contentStack.addArrangedSubview)

        installAppBackground()
        view.addSubview(scrollView)
        scrollView.addSubview(contentStack)
        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            contentStack.topAnchor.constraint(equalTo: scrollView.contentLayoutGuide.topAnchor, constant: 12),
            contentStack.widthAnchor.constraint(equalTo: scrollView.frameLayoutGuide.widthAnchor, constant: -2 * Layout.horizontalPadding),
            contentStack.leadingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.leadingAnchor, constant: Layout.horizontalPadding),
            contentStack.trailingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.trailingAnchor, constant: -Layout.horizontalPadding),
            contentStack.bottomAnchor.constraint(equalTo: scrollView.contentLayoutGuide.bottomAnchor, constant: -24)
        ])
    }

    func makeProtectionCard() -> UIView {
        let card = GradientCardView(colors: AppTheme.heroGradientColors)

        let liveDot = UIView()
        liveDot.backgroundColor = UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 1)
        liveDot.layer.cornerRadius = 3.5
        liveDot.layer.shadowColor = liveDot.backgroundColor?.cgColor
        liveDot.layer.shadowOpacity = 0.85
        liveDot.layer.shadowRadius = 5
        liveDot.layer.shadowOffset = .zero
        liveDot.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            liveDot.widthAnchor.constraint(equalToConstant: 7),
            liveDot.heightAnchor.constraint(equalToConstant: 7)
        ])
        liveDot.startPulseDotAnimation()
        self.liveDotView = liveDot
        let liveText = makeLabel(
            L10n.choose("KIỂM TRA AN TOÀN SỐ MIỄN PHÍ", "FREE DIGITAL SAFETY CHECK"),
            size: 10, weight: .bold, color: AppTheme.kickerColor
        )
        let liveRow = UIStackView(arrangedSubviews: [liveDot, liveText, UIView()])
        liveRow.alignment = .center
        liveRow.spacing = 6

        greetingName.font = AppTheme.font(size: 13, weight: .semibold, style: .subheadline)
        greetingName.adjustsFontForContentSizeCategory = true
        greetingName.textColor = AppTheme.mintColor
        greetingName.numberOfLines = 0

        let title = makeLabel(
            L10n.choose("Bạn có đang lướt mạng an toàn?", "Are you browsing safely?"),
            size: 26, weight: .bold, color: .white
        )
        title.accessibilityTraits = .header
        let subtitle = makeLabel(
            L10n.choose(
                "Kiểm tra hình ảnh, tin nhắn, đường link hoặc tài liệu đáng ngờ trước khi bạn tin tưởng, phản hồi hay chuyển tiền.",
                "Check a suspicious image, message, link or document before you trust, reply or make a payment."
            ),
            size: 13, weight: .regular, color: UIColor.white.withAlphaComponent(0.84)
        )
        let copy = UIStackView(arrangedSubviews: [liveRow, greetingName, title, subtitle])
        copy.axis = .vertical
        copy.spacing = 6
        copy.setCustomSpacing(10, after: title)

        safetyEyeView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            safetyEyeView.widthAnchor.constraint(equalToConstant: 134),
            safetyEyeView.heightAnchor.constraint(equalToConstant: 134)
        ])
        let header = UIStackView(arrangedSubviews: [copy, safetyEyeView])
        header.alignment = .center
        header.spacing = 10
        heroHeader = header

        var config = UIButton.Configuration.filled()
        config.title = L10n.text("Bắt đầu kiểm tra")
        config.image = UIImage(systemName: "viewfinder")
        config.imagePlacement = .leading
        config.imagePadding = 10
        config.baseBackgroundColor = AppTheme.primaryColor
        config.baseForegroundColor = .white
        config.cornerStyle = .medium
        config.contentInsets = .init(top: 14, leading: 20, bottom: 14, trailing: 20)
        config.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { attributes in
            var result = attributes
            result.font = AppTheme.font(size: 15, weight: .bold, style: .headline)
            return result
        }
        let button = UIButton(configuration: config)
        button.titleLabel?.numberOfLines = 0
        button.enableSoftPressAnimation()
        button.addTarget(self, action: #selector(didTapStartScan), for: .touchUpInside)
        button.accessibilityIdentifier = "overview.startScan"

        let stack = UIStackView(arrangedSubviews: [header, button])
        stack.axis = .vertical
        stack.spacing = 18
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 22),
            stack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 20),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -20),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -24)
        ])
        return card
    }

    func makeQuickServicesSection() -> UIView {
        let card = CardView()
        let kicker = makeLabel(L10n.choose("CÔNG CỤ MIỄN PHÍ", "FREE TOOLS"), size: 10, weight: .bold, color: AppTheme.primaryDarkColor)
        let title = makeLabel(
            L10n.choose("Kiểm tra nội dung đáng ngờ tại một nơi", "Check suspicious content in one place"),
            size: 19, weight: .bold, color: AppTheme.titleColor
        )
        let tools: [(ScanInputKind, String, String, String)] = [
            (.image, "viewfinder", L10n.choose("Hình ảnh & QR", "Images & QR"), L10n.choose("Đọc văn bản, mã QR và dấu hiệu bất thường.", "Read text, QR codes and visual warning signs.")),
            (.url, "link", L10n.choose("Link & tên miền", "Links & domains"), L10n.choose("Đối chiếu cấu trúc URL và nguồn dữ liệu.", "Review URL structure and threat intelligence.")),
            (.text, "text.bubble", L10n.choose("Tin nhắn & email", "Messages & email"), L10n.choose("Phát hiện mạo danh, thúc ép và bẫy OTP.", "Spot impersonation, urgency and OTP traps.")),
            (.pdf, "doc.text", L10n.choose("Tài liệu PDF", "PDF documents"), L10n.choose("Trích xuất và kiểm tra giấy báo, hóa đơn.", "Extract and review notices and invoices."))
        ]
        let buttons = tools.map { kind, symbol, name, desc -> UIView in
            let tile = UIButton(type: .system)
            tile.backgroundColor = AppTheme.surfaceMutedColor
            tile.layer.cornerRadius = 11
            tile.layer.borderWidth = 1
            tile.layer.borderColor = AppTheme.borderColor.cgColor
            tile.clipsToBounds = true
            tile.enableSoftPressAnimation()

            let topBar = UIView()
            topBar.backgroundColor = AppTheme.primaryColor.withAlphaComponent(0.65)
            topBar.isUserInteractionEnabled = false
            topBar.translatesAutoresizingMaskIntoConstraints = false
            tile.addSubview(topBar)

            let iconBox = UIView()
            iconBox.backgroundColor = AppTheme.softColor
            iconBox.layer.cornerRadius = 8
            iconBox.isUserInteractionEnabled = false
            iconBox.translatesAutoresizingMaskIntoConstraints = false
            let icon = UIImageView(image: UIImage(systemName: symbol))
            icon.tintColor = AppTheme.primaryDarkColor
            icon.contentMode = .scaleAspectFit
            icon.translatesAutoresizingMaskIntoConstraints = false
            iconBox.addSubview(icon)

            let arrow = UIImageView(image: UIImage(systemName: "arrow.up.right"))
            arrow.tintColor = AppTheme.primaryColor
            arrow.contentMode = .scaleAspectFit
            arrow.preferredSymbolConfiguration = .init(pointSize: 12, weight: .bold)
            let topIconRow = UIStackView(arrangedSubviews: [iconBox, UIView(), arrow])
            topIconRow.alignment = .center

            let nameLabel = makeLabel(name, size: 13.5, weight: .bold, color: AppTheme.titleColor)
            let descLabel = makeLabel(desc, size: 11, weight: .regular, color: AppTheme.secondaryTextColor)
            descLabel.numberOfLines = 2
            let inner = UIStackView(arrangedSubviews: [topIconRow, nameLabel, descLabel])
            inner.axis = .vertical
            inner.alignment = .fill
            inner.spacing = 6
            inner.setCustomSpacing(10, after: topIconRow)
            inner.isUserInteractionEnabled = false
            inner.translatesAutoresizingMaskIntoConstraints = false
            tile.addSubview(inner)
            NSLayoutConstraint.activate([
                topBar.topAnchor.constraint(equalTo: tile.topAnchor),
                topBar.leadingAnchor.constraint(equalTo: tile.leadingAnchor),
                topBar.trailingAnchor.constraint(equalTo: tile.trailingAnchor),
                topBar.heightAnchor.constraint(equalToConstant: 3),
                iconBox.widthAnchor.constraint(equalToConstant: 36),
                iconBox.heightAnchor.constraint(equalToConstant: 36),
                icon.centerXAnchor.constraint(equalTo: iconBox.centerXAnchor),
                icon.centerYAnchor.constraint(equalTo: iconBox.centerYAnchor),
                icon.widthAnchor.constraint(equalToConstant: 18),
                icon.heightAnchor.constraint(equalToConstant: 18),
                inner.topAnchor.constraint(equalTo: tile.topAnchor, constant: 14),
                inner.leadingAnchor.constraint(equalTo: tile.leadingAnchor, constant: 13),
                inner.trailingAnchor.constraint(equalTo: tile.trailingAnchor, constant: -13),
                inner.bottomAnchor.constraint(equalTo: tile.bottomAnchor, constant: -13)
            ])
            tile.addAction(UIAction { [weak self] _ in
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
                if let select = self?.onSelectScanMode {
                    select(kind)
                } else {
                    self?.onStartScan?()
                }
            }, for: .touchUpInside)
            return tile
        }

        let row1 = UIStackView(arrangedSubviews: [buttons[0], buttons[1]])
        row1.distribution = .fillEqually
        row1.spacing = 10
        let row2 = UIStackView(arrangedSubviews: [buttons[2], buttons[3]])
        row2.distribution = .fillEqually
        row2.spacing = 10
        adaptiveRows.append(contentsOf: [row1, row2])

        let stack = UIStackView(arrangedSubviews: [kicker, title, row1, row2])
        stack.axis = .vertical
        stack.spacing = 10
        stack.setCustomSpacing(4, after: kicker)
        stack.setCustomSpacing(14, after: title)
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 18),
            stack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 18),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -18),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -18)
        ])
        return card
    }

    func makeSafetyStepsCard() -> UIView {
        let card = CardView()
        let kicker = makeLabel(L10n.choose("AN TOÀN HƠN TRONG 3 BƯỚC", "SAFER IN THREE STEPS"), size: 10, weight: .bold, color: AppTheme.primaryDarkColor)
        let title = makeLabel(L10n.choose("Chậm lại một nhịp trước khi tin", "Pause before you trust"), size: 19, weight: .bold, color: AppTheme.titleColor)
        let steps: [(String, String, String)] = [
            ("01", L10n.choose("Nhận diện", "Recognize"), L10n.choose("Chú ý dấu hiệu mạo danh, thúc ép và yêu cầu chuyển tiền bất thường.", "Look for impersonation, urgency and unusual payment requests.")),
            ("02", L10n.choose("Kiểm chứng", "Verify"), L10n.choose("Kiểm tra ảnh, tin nhắn, đường link hoặc tài liệu qua nhiều tín hiệu.", "Check the image, message, link or document with multiple signals.")),
            ("03", L10n.choose("Xử lý an toàn", "Act safely"), L10n.choose("Dừng tương tác và liên hệ tổ chức qua kênh chính thức.", "Stop the interaction and contact the organization through an official channel."))
        ]
        let stepViews = steps.map { num, stepTitle, detail -> UIView in
            let badge = UILabel()
            badge.text = num
            badge.font = AppTheme.font(size: 12, weight: .bold)
            badge.textColor = AppTheme.primaryDarkColor
            badge.backgroundColor = AppTheme.softColor
            badge.textAlignment = .center
            badge.layer.cornerRadius = 8
            badge.clipsToBounds = true
            badge.translatesAutoresizingMaskIntoConstraints = false
            NSLayoutConstraint.activate([
                badge.widthAnchor.constraint(equalToConstant: 36),
                badge.heightAnchor.constraint(equalToConstant: 36)
            ])
            let heading = makeLabel(stepTitle, size: 14, weight: .bold, color: AppTheme.titleColor)
            let copy = makeLabel(detail, size: 12.5, weight: .regular, color: AppTheme.secondaryTextColor)
            let textStack = UIStackView(arrangedSubviews: [heading, copy])
            textStack.axis = .vertical
            textStack.spacing = 2
            let row = UIStackView(arrangedSubviews: [badge, textStack])
            row.alignment = .top
            row.spacing = 12
            return row
        }
        let stack = UIStackView(arrangedSubviews: [kicker, title] + stepViews)
        stack.axis = .vertical
        stack.spacing = 12
        stack.setCustomSpacing(4, after: kicker)
        stack.setCustomSpacing(14, after: title)
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 18),
            stack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 18),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -18),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -18)
        ])
        return card
    }

    func makeStatisticsSection() -> UIView {
        totalStat.setAccentColor(AppTheme.primaryColor)
        safeStat.setAccentColor(AppTheme.safeColor)
        suspiciousStat.setAccentColor(AppTheme.suspiciousColor)
        dangerStat.setAccentColor(AppTheme.dangerousColor)
        let rows = [[totalStat, safeStat], [suspiciousStat, dangerStat]].map { views in
            let row = UIStackView(arrangedSubviews: views)
            row.axis = .horizontal
            row.distribution = .fillEqually
            row.spacing = 10
            adaptiveRows.append(row)
            return row
        }
        averageLabel.font = .monospacedDigitSystemFont(ofSize: 17, weight: .bold)
        averageLabel.textColor = AppTheme.primaryColor
        averageLabel.accessibilityIdentifier = "overview.averageRisk"
        averageLabel.setContentHuggingPriority(.required, for: .horizontal)
        let averageTitle = makeLabel(L10n.text("Điểm rủi ro trung bình / 100"), size: 12, weight: .medium, color: AppTheme.secondaryTextColor)
        averageTitle.numberOfLines = 0
        let averageRow = UIStackView(arrangedSubviews: [averageTitle, averageLabel])
        averageRow.spacing = 12
        let stack = UIStackView(arrangedSubviews: [makeSectionHeading(L10n.choose("DỮ LIỆU AN TOÀN CỦA BẠN", "YOUR PERSONAL SAFETY DATA"), title: L10n.choose("Thống kê an toàn", "Safety statistics"))] + rows + [averageRow])
        stack.axis = .vertical
        stack.spacing = 10
        stack.setCustomSpacing(14, after: stack.arrangedSubviews[0])
        return stack
    }

    func makeAnalyticsSection() -> UIView {
        let stack = UIStackView(arrangedSubviews: [
            makeSectionHeading(L10n.text("PHÂN TÍCH"), title: L10n.text("Dữ liệu trực quan")),
            trendCard,
            distributionCard
        ])
        stack.axis = .vertical
        stack.spacing = 14
        stack.setCustomSpacing(14, after: stack.arrangedSubviews[0])
        return stack
    }

    func makeRecentSection() -> UIView {
        recordsLabel.text = "—"
        recordsLabel.font = .monospacedDigitSystemFont(ofSize: 12, weight: .semibold)
        recordsLabel.textColor = AppTheme.primaryDarkColor
        recordsLabel.setContentHuggingPriority(.required, for: .horizontal)
        var config = UIButton.Configuration.filled()
        config.title = L10n.choose("Kiểm tra mới", "New check")
        config.baseBackgroundColor = AppTheme.primaryColor
        config.baseForegroundColor = .white
        config.cornerStyle = .medium
        let button = UIButton(configuration: config)
        button.addTarget(self, action: #selector(didTapStartScan), for: .touchUpInside)
        button.setContentHuggingPriority(.required, for: .horizontal)
        button.heightAnchor.constraint(greaterThanOrEqualToConstant: 40).isActive = true
        let heading = UIStackView(arrangedSubviews: [
            makeSectionHeading("", title: L10n.choose("Lượt kiểm tra gần nhất", "Recent checks")), button
        ])
        heading.axis = .horizontal
        heading.alignment = .center
        heading.spacing = 8
        let stack = UIStackView(arrangedSubviews: [heading, recordsLabel, statusLabel, recentStack])
        stack.axis = .vertical
        stack.spacing = 14
        return stack
    }

    func makeSectionHeading(_ eyebrow: String, title: String) -> UIView {
        let label = makeLabel(title, size: 20, weight: .bold, color: AppTheme.titleColor)
        label.accessibilityTraits = .header
        guard !eyebrow.isEmpty else { return label }
        let kicker = makeLabel(eyebrow, size: 10, weight: .bold, color: AppTheme.primaryDarkColor)
        let stack = UIStackView(arrangedSubviews: [kicker, label])
        stack.axis = .vertical
        stack.spacing = 3
        return stack
    }

    func makeLabel(_ text: String, size: CGFloat, weight: UIFont.Weight, color: UIColor) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = AppTheme.font(size: size, weight: weight)
        label.adjustsFontForContentSizeCategory = true
        label.numberOfLines = 0
        label.textColor = color
        return label
    }
}

// MARK: - Data Loading

private extension OverviewViewController {

    func configureActions() {
        scrollView.refreshControl?.addTarget(self, action: #selector(didPullToRefresh), for: .valueChanged)
        NotificationCenter.default.addObserver(self, selector: #selector(didCompleteScan), name: .scanDidComplete, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(didChangeHistory), name: .historyDidChange, object: nil)
    }

    func loadHistory() {
        loadTask?.cancel()
        statusLabel.isHidden = false
        statusLabel.text = L10n.text("Đang cập nhật dữ liệu…")
        let service = historyService
        loadTask = Task { [weak self] in
            do {
                var items = try await service.fetchHistory()
                if AccountSession.shared.token != nil {
                    if let account = try? await service.fetchAccountHistory() {
                        items = HistoryService.merge(local: items, account: account)
                    }
                }
                guard !Task.isCancelled, let self else { return }
                scrollView.refreshControl?.endRefreshing()
                render(items: items)
            } catch {
                guard !Task.isCancelled, let self else { return }
                scrollView.refreshControl?.endRefreshing()
                statusLabel.isHidden = false
                statusLabel.text = L10n.text("Chưa thể tải dữ liệu mới. Kéo xuống để thử lại.")
            }
        }
    }

    func render(items: [ScanHistoryItem]) {
        let safeCount = items.filter { $0.riskLevel == .safe }.count
        let suspiciousCount = items.filter { $0.riskLevel == .suspicious }.count
        let dangerCount = items.filter { $0.riskLevel == .dangerous }.count
        totalStat.setValue(items.count)
        safeStat.setValue(safeCount)
        suspiciousStat.setValue(suspiciousCount)
        dangerStat.setValue(dangerCount)
        trendCard.configure(items: items)
        distributionCard.configure(
            safe: safeCount,
            suspicious: suspiciousCount,
            dangerous: dangerCount
        )
        averageLabel.text = items.isEmpty ? "—" : "\(Int((Double(items.reduce(0) { $0 + $1.riskScore }) / Double(items.count)).rounded()))"
        averageLabel.superview?.accessibilityValue = items.isEmpty ? L10n.text("Chưa có dữ liệu") : L10n.choose("\(averageLabel.text ?? "") trên 100", "\(averageLabel.text ?? "") out of 100")

        recentStack.arrangedSubviews.forEach {
            recentStack.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        let safePercent = items.isEmpty ? 100 : Int((Double(safeCount) / Double(items.count) * 100).rounded())
        let eyeSummary = items.isEmpty
            ? "AI · OCR · URL"
            : L10n.choose("\(items.count) lượt · \(safePercent)% an toàn", "\(items.count) checks · \(safePercent)% safe")
        safetyEyeView.configure(summaryText: eyeSummary)
        let recentItems = Array(items.prefix(5))
        recordsLabel.text = L10n.choose("\(recentItems.count) bản ghi", "\(recentItems.count) records")
        statusLabel.isHidden = !recentItems.isEmpty
        statusLabel.text = recentItems.isEmpty
            ? L10n.text("Chưa có lần kiểm tra nào. Chọn loại nội dung để bắt đầu.")
            : nil
        recentItems.forEach { recentStack.addArrangedSubview(makeRecentRow(item: $0)) }
        if view.window != nil {
            recentStack.animateFadeAndSlideIn(distance: 5)
        }
    }

    func makeRecentRow(item: ScanHistoryItem) -> UIView {
        let card = UIButton(type: .system)
        card.backgroundColor = AppTheme.cardBackgroundColor
        card.layer.cornerRadius = 12
        card.layer.cornerCurve = .continuous
        card.layer.borderWidth = 1
        card.layer.borderColor = AppTheme.borderColor.cgColor
        card.enableSoftPressAnimation()
        card.addAction(UIAction { [weak self] _ in
            self?.navigationController?.pushViewController(HistoryDetailViewController(item: item), animated: true)
        }, for: .touchUpInside)

        let leftStrip = UIView()
        leftStrip.backgroundColor = AppTheme.borderColor(for: item.riskLevel)
        leftStrip.layer.cornerRadius = 1.5
        leftStrip.isUserInteractionEnabled = false
        leftStrip.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(leftStrip)

        let kind = ScanInputKind(rawValue: item.sourceType ?? "") ?? .image
        let thumbnail = UIImageView(image: UIImage(systemName: kind.symbol))
        thumbnail.contentMode = .center
        thumbnail.backgroundColor = AppTheme.softBackgroundColor(for: item.riskLevel)
        thumbnail.tintColor = AppTheme.color(for: item.riskLevel)
        thumbnail.layer.cornerRadius = 10
        thumbnail.isAccessibilityElement = false

        let filename = makeLabel(item.listTitle, size: 14, weight: .semibold, color: AppTheme.titleColor)
        filename.numberOfLines = 2
        filename.lineBreakMode = .byTruncatingMiddle
        let date = makeLabel(item.createdAt?.backendDateDisplayText ?? L10n.text("Không rõ thời gian"), size: 11, weight: .regular, color: AppTheme.secondaryTextColor)
        let risk = makeLabel(item.riskLevel.displayName, size: 11, weight: .bold, color: AppTheme.color(for: item.riskLevel))
        let labels = UIStackView(arrangedSubviews: [filename, date, risk])
        labels.axis = .vertical
        labels.spacing = 4
        let score = makeLabel("\(item.riskScore)", size: 22, weight: .bold, color: AppTheme.color(for: item.riskLevel))
        score.font = .monospacedDigitSystemFont(ofSize: 22, weight: .bold)
        score.textAlignment = .center
        let scoreCaption = makeLabel("/100", size: 9, weight: .medium, color: AppTheme.secondaryTextColor)
        scoreCaption.textAlignment = .center
        let scoreStack = UIStackView(arrangedSubviews: [score, scoreCaption])
        scoreStack.axis = .vertical
        scoreStack.spacing = 1
        scoreStack.setContentHuggingPriority(.required, for: .horizontal)
        scoreStack.setContentCompressionResistancePriority(.required, for: .horizontal)
        let row = UIStackView(arrangedSubviews: [thumbnail, labels, scoreStack])
        row.axis = .horizontal
        row.alignment = .center
        row.spacing = 12
        row.isUserInteractionEnabled = false
        row.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(row)
        NSLayoutConstraint.activate([
            leftStrip.leadingAnchor.constraint(equalTo: card.leadingAnchor),
            leftStrip.centerYAnchor.constraint(equalTo: card.centerYAnchor),
            leftStrip.widthAnchor.constraint(equalToConstant: 3.5),
            leftStrip.heightAnchor.constraint(equalToConstant: 36),
            thumbnail.widthAnchor.constraint(equalToConstant: 42),
            thumbnail.heightAnchor.constraint(equalToConstant: 42),
            row.topAnchor.constraint(equalTo: card.topAnchor, constant: 13),
            row.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 14),
            row.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -14),
            row.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -13)
        ])

        return card
    }
}

// MARK: - Actions

private extension OverviewViewController {

    func animateEntranceIfNeeded() {
        guard !hasAnimatedEntrance else { return }
        hasAnimatedEntrance = true
        for (index, section) in contentStack.arrangedSubviews.enumerated() {
            section.animateFadeAndSlideIn(delay: Double(index) * 0.055, distance: 12)
        }
    }

    @objc func didTapStartScan() { onStartScan?() }
    @objc func didPullToRefresh() { loadHistory() }
    @objc func didCompleteScan() { loadHistory() }
    @objc func didChangeHistory() { loadHistory() }
}

final class OverviewStatView: CardView {

    // MARK: - Properties

    private let iconView = UIImageView()
    private let valueLabel = UILabel()
    private let titleLabel = UILabel()
    private let bottomAccentBar = UIView()
    private var countTask: Task<Void, Never>?
    private var displayedValue = 0
    private var targetValue: Int?

    // MARK: - Initialization

    init(title: String, systemImageName: String) {
        super.init(frame: .zero)
        titleLabel.text = title
        iconView.image = UIImage(systemName: systemImageName)
        setupUI()
    }

    required init?(coder: NSCoder) {
        fatalError("OverviewStatView chỉ được sử dụng bằng code.")
    }

    isolated deinit {
        countTask?.cancel()
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if window == nil {
            countTask?.cancel()
            if let targetValue { updateValue(targetValue) }
        }
    }

    // MARK: - Configuration

    func setValue(_ value: Int) {
        countTask?.cancel()
        targetValue = value
        accessibilityValue = String(value)
        guard !UIAccessibility.isReduceMotionEnabled, window != nil, displayedValue != value else {
            updateValue(value)
            return
        }
        let startValue = displayedValue
        countTask = Task { [weak self] in
            for step in 1...18 {
                do { try await Task.sleep(for: .milliseconds(28)) } catch { return }
                guard !Task.isCancelled, let self else { return }
                if UIAccessibility.isReduceMotionEnabled {
                    updateValue(value)
                    return
                }
                let progress = 1 - pow(1 - Double(step) / 18, 3)
                updateValue(startValue + Int((Double(value - startValue) * progress).rounded()))
            }
        }
    }

    func setAccentColor(_ color: UIColor) {
        iconView.tintColor = color
        iconView.backgroundColor = color.withAlphaComponent(0.1)
        bottomAccentBar.backgroundColor = color
        valueLabel.textColor = AppTheme.titleColor
    }

    private func updateValue(_ value: Int) {
        displayedValue = value
        valueLabel.text = "\(value)"
    }

    // MARK: - Setup UI

    private func setupUI() {
        clipsToBounds = true
        iconView.contentMode = .center
        iconView.preferredSymbolConfiguration = .init(pointSize: 17, weight: .semibold)
        iconView.layer.cornerRadius = 9
        iconView.translatesAutoresizingMaskIntoConstraints = false
        valueLabel.text = "—"
        valueLabel.font = .monospacedDigitSystemFont(ofSize: 28, weight: .bold)
        titleLabel.font = .systemFont(ofSize: 11.5, weight: .medium)
        titleLabel.textColor = AppTheme.secondaryTextColor
        titleLabel.numberOfLines = 0

        bottomAccentBar.backgroundColor = AppTheme.primaryColor
        bottomAccentBar.translatesAutoresizingMaskIntoConstraints = false
        addSubview(bottomAccentBar)

        let top = UIStackView(arrangedSubviews: [iconView, UIView(), valueLabel])
        top.axis = .horizontal
        top.alignment = .center
        top.spacing = 8
        let stack = UIStackView(arrangedSubviews: [top, titleLabel])
        stack.axis = .vertical
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: topAnchor, constant: 15),
            stack.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 15),
            stack.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -15),
            stack.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -17),
            iconView.widthAnchor.constraint(equalToConstant: 36),
            iconView.heightAnchor.constraint(equalToConstant: 36),
            bottomAccentBar.leadingAnchor.constraint(equalTo: leadingAnchor),
            bottomAccentBar.trailingAnchor.constraint(equalTo: trailingAnchor),
            bottomAccentBar.bottomAnchor.constraint(equalTo: bottomAnchor),
            bottomAccentBar.heightAnchor.constraint(equalToConstant: 3.5)
        ])
        isAccessibilityElement = true
        accessibilityLabel = titleLabel.text
        accessibilityValue = L10n.text("Đang tải")
    }
}
