import UIKit

/// Matches web `.scan-result-header` + `.scan-plain-verdict` + source preview.
final class AnalysisSummaryCardView: CardView {
    private let contentStack = UIStackView()
    private let liveIndicatorDot = UIView()
    private let liveLabel = UILabel()
    private let titleLabel = UILabel()
    private let subtitleLabel = UILabel()
    private let resultPanel = UIView()
    private let verdictAccentBar = UIView()
    private let badgeView = RiskBadgeView()
    private let scoreRing = RiskScoreView()
    private let riskRow = UIStackView()
    private let statusMessageLabel = UILabel()
    private let verdictNoteLabel = UILabel()
    private let imageView = RemoteImageView()
    private let sourceLabel = UILabel()
    private let filenameLabel = UILabel()
    private let excerptLabel = UILabel()
    private let dateLabel = UILabel()
    private var targetScore = 0
    private var imageHeight: NSLayoutConstraint?
    private var scoreAnimationTask: Task<Void, Never>?
    private var riskLevel: RiskLevel = .safe

    override init(frame: CGRect) {
        super.init(frame: frame)
        setupUI()
        updateRiskLayout()
        registerForTraitChanges([UITraitPreferredContentSizeCategory.self]) { (card: AnalysisSummaryCardView, _) in
            card.updateRiskLayout()
        }
        registerForTraitChanges([UITraitUserInterfaceStyle.self]) { (card: AnalysisSummaryCardView, _) in
            card.applyVerdictPanelStyle()
        }
        imageHeight = imageView.heightAnchor.constraint(equalToConstant: 140)
        imageHeight?.priority = .defaultHigh
        imageHeight?.isActive = true
        imageView.heightAnchor.constraint(lessThanOrEqualToConstant: 320).isActive = true
        NotificationCenter.default.addObserver(self, selector: #selector(motionPreferenceChanged), name: UIAccessibility.reduceMotionStatusDidChangeNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(showFinalResult), name: UIApplication.willResignActiveNotification, object: nil)
    }

    required init?(coder: NSCoder) { fatalError("Use init(frame:)") }

    isolated deinit {
        scoreAnimationTask?.cancel()
        NotificationCenter.default.removeObserver(self)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if window == nil { showFinalResult() }
    }

    func configure(
        image: UIImage? = nil,
        remoteURL: URL? = nil,
        filename: String,
        dateText: String,
        score: Int,
        level: RiskLevel,
        sourceKind: ScanInputKind = .image,
        excerpt: String? = nil,
        verdictReason: String? = nil,
        showsPreview: Bool = true
    ) {
        let normalizedScore = min(max(score, 0), 100)
        riskLevel = level
        scoreAnimationTask?.cancel()
        targetScore = normalizedScore
        liveLabel.text = L10n.choose("ĐÃ PHÂN TÍCH XONG", "ANALYSIS COMPLETE")
        titleLabel.text = L10n.choose("Kết quả kiểm tra", "Check result")
        subtitleLabel.text = L10n.choose(
            "Giải thích ngắn gọn để mọi người đều có thể hiểu và xử lý an toàn.",
            "A clear explanation to help you understand and respond safely."
        )
        badgeView.configure(level: level)
        applyVerdictPanelStyle()
        scoreRing.configure(level: level, finalScore: normalizedScore)
        scoreRing.display(score: normalizedScore, progress: Float(normalizedScore) / 100)

        let customReason = (verdictReason ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        switch level {
        case .safe:
            statusMessageLabel.text = L10n.choose("Nguy cơ lừa đảo thấp", "Low scam risk")
            verdictNoteLabel.text = customReason.isEmpty ? L10n.choose("Hệ thống chưa tìm thấy tín hiệu mạnh. Bạn vẫn nên kiểm tra lại nếu nội dung liên quan đến tiền, mật khẩu hoặc thông tin cá nhân.", "The system has not found strong signals. Still verify content involving money, passwords or personal information.") : customReason
        case .suspicious:
            statusMessageLabel.text = L10n.choose("Nội dung đáng nghi", "Suspicious content")
            verdictNoteLabel.text = customReason.isEmpty ? L10n.choose("Đừng làm theo ngay. Hãy tự liên hệ đơn vị được nhắc đến bằng số điện thoại hoặc website chính thức để xác minh.", "Do not act immediately. Contact the organization using its official phone number or website to verify.") : customReason
        case .dangerous:
            statusMessageLabel.text = L10n.choose("Nguy cơ lừa đảo cao", "High scam risk")
            verdictNoteLabel.text = customReason.isEmpty ? L10n.choose("Không bấm đường link, không chuyển tiền và không cung cấp mật khẩu, mã OTP hay thông tin ngân hàng.", "Do not click links, transfer money or share passwords, OTP codes or banking information.") : customReason
        }
        sourceLabel.text = L10n.choose("ĐÃ KIỂM TRA · \(sourceKind.title.uppercased())", "CHECKED · \(sourceKind.title.uppercased())")
        filenameLabel.text = filename
        dateLabel.text = dateText
        let text = (excerpt ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        excerptLabel.text = text
        excerptLabel.isHidden = text.isEmpty || text == filename || sourceKind == .image
        imageView.cancelLoading()
        imageView.isHidden = sourceKind != .image || !showsPreview
        if sourceKind == .image {
            if let image {
                imageView.image = image
                imageView.contentMode = .scaleAspectFit
                fitImage(image)
            } else {
                imageView.contentMode = .center
                imageView.load(url: remoteURL, placeholder: UIImage(systemName: "photo")) { [weak self] loaded in
                    self?.imageView.contentMode = loaded ? .scaleAspectFit : .center
                    if loaded, let image = self?.imageView.image { self?.fitImage(image) }
                }
            }
        }
    }

    private func applyVerdictPanelStyle() {
        resultPanel.backgroundColor = AppTheme.softBackgroundColor(for: riskLevel)
        verdictAccentBar.backgroundColor = AppTheme.borderColor(for: riskLevel)
        resultPanel.layer.borderColor = AppTheme.borderColor(for: riskLevel).withAlphaComponent(0.25).resolvedColor(with: traitCollection).cgColor
    }

    private func fitImage(_ image: UIImage) {
        imageHeight?.isActive = false
        imageHeight = imageView.heightAnchor.constraint(equalTo: imageView.widthAnchor, multiplier: image.size.height / max(image.size.width, 1))
        imageHeight?.priority = .defaultHigh
        imageHeight?.isActive = true
    }

    func prepareForReveal() {
        showFinalResult()
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        display(score: 0, progress: 0)
    }

    func animateResult(delay: TimeInterval = 0.18, emitsFeedback: Bool = false) {
        prepareForReveal()
        if emitsFeedback {
            UINotificationFeedbackGenerator().notificationOccurred(riskLevel == .safe ? .success : .warning)
        }
        guard !UIAccessibility.isReduceMotionEnabled, targetScore > 0 else {
            showFinalResult()
            return
        }
        scoreAnimationTask = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(max(0, delay))) } catch { return }
            let start = CACurrentMediaTime()
            while !Task.isCancelled {
                guard let self else { return }
                guard window != nil, UIApplication.shared.applicationState == .active,
                      !UIAccessibility.isReduceMotionEnabled else {
                    showFinalResult()
                    return
                }
                let elapsed = min((CACurrentMediaTime() - start) / 1.3, 1)
                let eased = 1 - pow(1 - elapsed, 2)
                display(score: Int((Double(targetScore) * eased).rounded()),
                        progress: Float(Double(targetScore) * eased / 100))
                if elapsed >= 1 {
                    showFinalResult()
                    return
                }
                do { try await Task.sleep(for: .milliseconds(16)) } catch { return }
            }
        }
    }

    @objc func showFinalResult() {
        scoreAnimationTask?.cancel()
        scoreAnimationTask = nil
        resultPanel.layer.removeAllAnimations()
        resultPanel.alpha = 1
        display(score: targetScore, progress: Float(targetScore) / 100)
    }

    @objc private func motionPreferenceChanged() {
        if UIAccessibility.isReduceMotionEnabled { showFinalResult() }
    }

    private func display(score: Int, progress: Float) {
        scoreRing.display(score: score, progress: progress)
    }

    private func updateRiskLayout() {
        let largeText = traitCollection.preferredContentSizeCategory >= .extraExtraExtraLarge
        riskRow.axis = largeText ? .vertical : .horizontal
        riskRow.alignment = largeText ? .leading : .center
    }

    private func setupUI() {
        translatesAutoresizingMaskIntoConstraints = false
        layer.cornerRadius = 12
        contentStack.axis = .vertical
        contentStack.spacing = 14
        contentStack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(contentStack)

        liveIndicatorDot.backgroundColor = AppTheme.primaryColor
        liveIndicatorDot.layer.cornerRadius = 3.5
        liveIndicatorDot.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            liveIndicatorDot.widthAnchor.constraint(equalToConstant: 7),
            liveIndicatorDot.heightAnchor.constraint(equalToConstant: 7)
        ])
        liveLabel.font = AppTheme.font(size: 10, weight: .bold, style: .caption2)
        liveLabel.textColor = AppTheme.primaryDarkColor
        let liveRow = UIStackView(arrangedSubviews: [liveIndicatorDot, liveLabel])
        liveRow.alignment = .center
        liveRow.spacing = 6

        titleLabel.font = AppTheme.displayFont(size: 22, weight: .bold)
        titleLabel.textColor = AppTheme.titleColor
        titleLabel.numberOfLines = 0
        subtitleLabel.font = AppTheme.font(size: 13)
        subtitleLabel.textColor = AppTheme.secondaryTextColor
        subtitleLabel.numberOfLines = 0

        let badgeRow = UIStackView(arrangedSubviews: [badgeView, UIView()])
        badgeRow.alignment = .leading

        let headerLeft = UIStackView(arrangedSubviews: [liveRow, titleLabel, subtitleLabel, badgeRow])
        headerLeft.axis = .vertical
        headerLeft.spacing = 6
        headerLeft.setCustomSpacing(10, after: subtitleLabel)

        riskRow.addArrangedSubview(headerLeft)
        riskRow.addArrangedSubview(scoreRing)
        riskRow.spacing = 14

        let headerDivider = UIView()
        headerDivider.backgroundColor = AppTheme.borderColor
        headerDivider.translatesAutoresizingMaskIntoConstraints = false
        headerDivider.heightAnchor.constraint(equalToConstant: 1).isActive = true

        // Matches web .scan-plain-verdict with 4px left border
        resultPanel.layer.cornerRadius = 10
        resultPanel.layer.cornerCurve = .continuous
        resultPanel.layer.borderWidth = 1
        resultPanel.clipsToBounds = true

        verdictAccentBar.translatesAutoresizingMaskIntoConstraints = false
        resultPanel.addSubview(verdictAccentBar)

        let verdictKicker = label(L10n.choose("GIẢI THÍCH KẾT QUẢ", "RESULT EXPLANATION"), style: .caption2, color: AppTheme.primaryDarkColor)
        verdictKicker.font = AppTheme.font(size: 10, weight: .bold, style: .caption2)
        statusMessageLabel.font = AppTheme.font(size: 17, weight: .bold, style: .headline)
        statusMessageLabel.adjustsFontForContentSizeCategory = true
        statusMessageLabel.textColor = AppTheme.titleColor
        statusMessageLabel.numberOfLines = 0
        verdictNoteLabel.font = AppTheme.font(size: 13.5, style: .subheadline)
        verdictNoteLabel.adjustsFontForContentSizeCategory = true
        verdictNoteLabel.textColor = AppTheme.secondaryTextColor
        verdictNoteLabel.numberOfLines = 0

        let resultStack = UIStackView(arrangedSubviews: [verdictKicker, statusMessageLabel, verdictNoteLabel])
        resultStack.axis = .vertical
        resultStack.spacing = 6
        resultStack.translatesAutoresizingMaskIntoConstraints = false
        resultPanel.addSubview(resultStack)

        sourceLabel.font = AppTheme.font(size: 10, weight: .bold, style: .caption2)
        sourceLabel.adjustsFontForContentSizeCategory = true
        sourceLabel.textColor = AppTheme.primaryDarkColor
        sourceLabel.numberOfLines = 0
        filenameLabel.font = AppTheme.font(size: 15, weight: .semibold, style: .subheadline)
        filenameLabel.adjustsFontForContentSizeCategory = true
        filenameLabel.textColor = AppTheme.titleColor
        filenameLabel.numberOfLines = 0
        excerptLabel.font = .preferredFont(forTextStyle: .footnote)
        excerptLabel.adjustsFontForContentSizeCategory = true
        excerptLabel.textColor = AppTheme.secondaryTextColor
        excerptLabel.numberOfLines = 3
        excerptLabel.lineBreakMode = .byTruncatingTail
        dateLabel.font = .preferredFont(forTextStyle: .caption1)
        dateLabel.adjustsFontForContentSizeCategory = true
        dateLabel.textColor = AppTheme.secondaryTextColor
        dateLabel.numberOfLines = 0
        imageView.backgroundColor = AppTheme.fieldBackgroundColor
        imageView.tintColor = AppTheme.secondaryTextColor
        imageView.layer.cornerRadius = 10
        imageView.clipsToBounds = true
        imageView.isAccessibilityElement = true
        imageView.accessibilityLabel = L10n.text("Ảnh đã kiểm tra")
        let sourceStack = UIStackView(arrangedSubviews: [sourceLabel, filenameLabel, imageView, excerptLabel, dateLabel])
        sourceStack.axis = .vertical
        sourceStack.spacing = 6

        [riskRow, headerDivider, resultPanel, sourceStack].forEach(contentStack.addArrangedSubview)

        NSLayoutConstraint.activate([
            contentStack.topAnchor.constraint(equalTo: topAnchor, constant: 18),
            contentStack.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 18),
            contentStack.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -18),
            contentStack.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -18),
            verdictAccentBar.topAnchor.constraint(equalTo: resultPanel.topAnchor),
            verdictAccentBar.bottomAnchor.constraint(equalTo: resultPanel.bottomAnchor),
            verdictAccentBar.leadingAnchor.constraint(equalTo: resultPanel.leadingAnchor),
            verdictAccentBar.widthAnchor.constraint(equalToConstant: 4),
            resultStack.topAnchor.constraint(equalTo: resultPanel.topAnchor, constant: 14),
            resultStack.leadingAnchor.constraint(equalTo: verdictAccentBar.trailingAnchor, constant: 14),
            resultStack.trailingAnchor.constraint(equalTo: resultPanel.trailingAnchor, constant: -14),
            resultStack.bottomAnchor.constraint(equalTo: resultPanel.bottomAnchor, constant: -14)
        ])
    }

    private func label(_ text: String, style: UIFont.TextStyle, color: UIColor) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = .preferredFont(forTextStyle: style)
        label.adjustsFontForContentSizeCategory = true
        label.textColor = color
        label.numberOfLines = 0
        return label
    }
}
