import UIKit

final class ScanResultViewController: UIViewController {

    // MARK: - Properties

    private let result: ScanResult
    private let image: UIImage?

    // MARK: - UI Components

    private let scrollView = UIScrollView()
    private let contentStack = UIStackView()
    private var hasAnimatedEntrance = false
    private weak var summaryCard: AnalysisSummaryCardView?
    private weak var feedbackEditor: UIView?

    // MARK: - Initialization

    init(result: ScanResult, image: UIImage? = nil) {
        self.result = result
        self.image = image
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("ScanResultViewController chỉ được khởi tạo bằng code.")
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        setupUI()
        NotificationCenter.default.addObserver(self, selector: #selector(revealFeedbackEditor),
                                               name: UIResponder.keyboardDidShowNotification, object: nil)
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        summaryCard?.prepareForReveal()
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        let firstAppearance = !hasAnimatedEntrance
        animateEntranceIfNeeded()
        animateResultValues(emitsFeedback: firstAppearance)
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        summaryCard?.showFinalResult()
    }
}

// MARK: - Setup UI

private extension ScanResultViewController {

    func animateEntranceIfNeeded() {
        guard !hasAnimatedEntrance else { return }
        hasAnimatedEntrance = true
        for (index, card) in contentStack.arrangedSubviews.enumerated() {
            card.animateFadeAndSlideIn(delay: Double(index) * 0.05, distance: 12)
        }
    }

    func animateResultValues(emitsFeedback: Bool) {
        summaryCard?.animateResult(delay: 0.12, emitsFeedback: emitsFeedback)
    }

    func setupUI() {
        navigationItem.title = L10n.text("Kết quả phân tích")
        navigationItem.rightBarButtonItem = UIBarButtonItem(image: UIImage(systemName: "square.and.arrow.up"), style: .plain, target: self, action: #selector(shareResult))
        navigationItem.rightBarButtonItem?.accessibilityLabel = L10n.text("Xuất báo cáo PDF")
        view.backgroundColor = AppTheme.pageBackgroundColor
        navigationItem.largeTitleDisplayMode = .never
        navigationItem.backButtonDisplayMode = .minimal

        scrollView.alwaysBounceVertical = true
        scrollView.contentInset.bottom = 110
        scrollView.verticalScrollIndicatorInsets.bottom = 110
        scrollView.translatesAutoresizingMaskIntoConstraints = false
        contentStack.axis = .vertical
        contentStack.spacing = 14
        contentStack.translatesAutoresizingMaskIntoConstraints = false

        scrollView.keyboardDismissMode = .interactive

        // 1. Summary Header + Verdict (matches web .scan-result-header & .scan-plain-verdict)
        contentStack.addArrangedSubview(makeHeroCard())

        // 2. View Text disclosure (matches web .check-text-disclosure)
        let urlHighlights = (result.phishVNURLs ?? []).map(\.url)
        let textTitle = isImageResult
            ? L10n.choose("Xem văn bản đọc từ ảnh", "View text read from image")
            : L10n.choose("Xem văn bản đã kiểm tra", "View checked text")
        contentStack.addArrangedSubview(DisclosureCardView(
            title: textTitle, symbol: "text.viewfinder",
            body: RecognizedTextView(text: result.extractedText, highlights: result.highlightedTerms + urlHighlights),
            expanded: false
        ))

        // 3. Scam Detector / Gemini AI Explanation Card (matches web .scan-gemini-explanation)
        contentStack.addArrangedSubview(makeGeminiExplanationCard())

        // 4. What to do now (matches web .scan-primary-action)
        if !result.suggestedAction.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            contentStack.addArrangedSubview(makePrimaryActionCard())
        }

        // 5. Annotated image regions if any
        if let image, let dimensions = result.imageDimensions,
           let regions = result.imageAnnotations, !regions.isEmpty {
            contentStack.addArrangedSubview(AnnotatedImageView(image: image, dimensions: dimensions, regions: regions))
            let regionText = regions.enumerated().map { index, region in
                "\(index + 1). " + [region.label, region.reason].compactMap { $0 }.joined(separator: " · ")
            }.joined(separator: "\n")
            contentStack.addArrangedSubview(makeInfo(L10n.text("Vùng ảnh cần chú ý"), regionText, symbol: "viewfinder"))
        }

        // 6. Evidence and Explanation Components (matches web .scan-evidence-disclosure)
        contentStack.addArrangedSubview(makeEvidenceComponentsCard())

        // 7. Image Analysis / Grad-CAM (matches web .scan-gradcam-card)
        if isImageResult {
            let gradCAM = GradCAMComparisonView(result: result, originalImage: image)
            contentStack.addArrangedSubview(gradCAM)
        }

        // 8. QR Codes & PDF Document Info (matches web .scan-readable-content)
        if let qrCodes = result.qrCodes, !qrCodes.isEmpty {
            contentStack.addArrangedSubview(DisclosureCardView(
                title: L10n.choose("Nội dung mã QR tìm thấy (\(qrCodes.count))", "QR code content found (\(qrCodes.count))"),
                symbol: "qrcode",
                body: RecognizedTextView(text: qrCodes.joined(separator: "\n\n")),
                expanded: true
            ))
        }
        if let info = result.documentInfo {
            let pageCount = L10n.choose("Đã đọc \(info.processedPages)/\(info.pageCount) trang.",
                                       "Read \(info.processedPages)/\(info.pageCount) pages.")
            let scope = info.truncated
                ? L10n.choose(" Giới hạn xử lý 10 trang đầu.", " Limited to the first 10 pages.")
                : L10n.choose(" Đã xử lý toàn bộ tài liệu.", " Entire document processed.")
            contentStack.addArrangedSubview(makeInfo(L10n.text("Phạm vi đọc tài liệu"), pageCount + scope, symbol: "doc.text"))
        }

        // 9. User Feedback (matches web .scan-feedback-card)
        let feedback = ResultFeedbackView(result: result)
        feedback.onEditorFocus = { [weak self] editor in self?.feedbackEditor = editor }
        contentStack.addArrangedSubview(feedback)

        installAppBackground()
        view.addSubview(scrollView)
        scrollView.addSubview(contentStack)
        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor),
            contentStack.topAnchor.constraint(equalTo: scrollView.contentLayoutGuide.topAnchor, constant: 12),
            contentStack.widthAnchor.constraint(equalTo: scrollView.frameLayoutGuide.widthAnchor, constant: -2 * 18),
            contentStack.leadingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.leadingAnchor, constant: 18),
            contentStack.trailingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.trailingAnchor, constant: -18),
            contentStack.bottomAnchor.constraint(equalTo: scrollView.contentLayoutGuide.bottomAnchor, constant: -28)
        ])
    }

    func makeHeroCard() -> UIView {
        let card = AnalysisSummaryCardView()
        let verdictReason = result.analysisBreakdown?.verdict?.reason ?? result.explanation
        card.configure(
            image: image,
            remoteURL: Constants.mediaURL(from: result.imageURL),
            filename: result.originalFilename ?? L10n.text("Nội dung vừa kiểm tra"),
            dateText: result.createdAt?.backendDateDisplayText ?? L10n.text("Vừa hoàn tất"),
            score: result.riskScore,
            level: result.riskLevel,
            sourceKind: ScanInputKind(rawValue: result.sourceType ?? "image") ?? .image,
            excerpt: result.extractedText,
            verdictReason: verdictReason,
            showsPreview: image == nil || result.imageDimensions == nil || (result.imageAnnotations ?? []).isEmpty
        )
        summaryCard = card
        return card
    }

    /// Matches web `.scan-gemini-explanation` with left green accent border and "AI Hỏi / Ask" pill button.
    func makeGeminiExplanationCard() -> UIView {
        let card = CardView()
        card.clipsToBounds = true
        let leftBar = UIView()
        leftBar.backgroundColor = AppTheme.primaryDarkColor
        leftBar.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(leftBar)

        let vision = result.visionAnalysis
        let aiItems = vision?.explanation_items ?? []
        let hasAIAnalysis = vision?.explanation_source == "vision_language_model" && !aiItems.isEmpty

        let kicker = UILabel()
        kicker.text = "SCAM DETECTOR"
        kicker.font = AppTheme.font(size: 10, weight: .bold)
        kicker.textColor = AppTheme.primaryDarkColor

        let title = UILabel()
        title.text = hasAIAnalysis
            ? L10n.choose("Giải thích kết quả", "Result explanation")
            : L10n.choose("Hỏi thêm về kết quả này", "Ask about this result")
        title.font = AppTheme.font(size: 16, weight: .bold)
        title.textColor = AppTheme.titleColor
        title.numberOfLines = 0

        let titleStack = UIStackView(arrangedSubviews: [kicker, title])
        titleStack.axis = .vertical
        titleStack.spacing = 3

        var askConfig = UIButton.Configuration.filled()
        askConfig.title = L10n.choose("AI Hỏi", "AI Ask")
        askConfig.image = UIImage(systemName: "sparkles")
        askConfig.imagePadding = 6
        askConfig.baseBackgroundColor = AppTheme.primaryDarkColor
        askConfig.baseForegroundColor = .white
        askConfig.cornerStyle = .capsule
        askConfig.contentInsets = .init(top: 7, leading: 12, bottom: 7, trailing: 12)
        askConfig.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { attr in
            var updated = attr
            updated.font = AppTheme.font(size: 12, weight: .bold)
            return updated
        }
        let askButton = UIButton(configuration: askConfig)
        askButton.setContentHuggingPriority(.required, for: .horizontal)
        askButton.addTarget(self, action: #selector(openExplanationAssistant), for: .touchUpInside)

        let header = UIStackView(arrangedSubviews: [titleStack, askButton])
        header.alignment = .center
        header.spacing = 12

        let stack = UIStackView(arrangedSubviews: [header])
        stack.axis = .vertical
        stack.spacing = 10
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)

        if hasAIAnalysis {
            if vision?.gradcam_used == true {
                let source = UILabel()
                source.text = L10n.choose(
                    "AI thị giác đã nhận ảnh gốc và bản đồ Grad-CAM của ResNet18.",
                    "Vision AI received the original image and the ResNet18 Grad-CAM map."
                )
                source.font = AppTheme.font(size: 12, weight: .medium)
                source.textColor = AppTheme.primaryDarkColor
                source.numberOfLines = 0
                stack.addArrangedSubview(source)
            }
            for (index, item) in aiItems.enumerated() {
                let row = UIView()
                row.backgroundColor = AppTheme.fieldBackgroundColor
                row.layer.cornerRadius = 9
                row.layer.borderWidth = 1
                row.layer.borderColor = AppTheme.borderColor.cgColor

                let numBadge = UILabel()
                numBadge.text = "\(index + 1)"
                numBadge.font = AppTheme.font(size: 10, weight: .bold)
                numBadge.textColor = AppTheme.primaryDarkColor
                numBadge.backgroundColor = AppTheme.softColor
                numBadge.textAlignment = .center
                numBadge.layer.cornerRadius = 6
                numBadge.clipsToBounds = true
                numBadge.translatesAutoresizingMaskIntoConstraints = false
                NSLayoutConstraint.activate([
                    numBadge.widthAnchor.constraint(equalToConstant: 22),
                    numBadge.heightAnchor.constraint(equalToConstant: 22)
                ])

                let obsLabel = UILabel()
                obsLabel.text = item.observation ?? L10n.choose("Chi tiết nhận diện", "Identified detail")
                obsLabel.font = AppTheme.font(size: 13, weight: .bold)
                obsLabel.textColor = AppTheme.titleColor
                obsLabel.numberOfLines = 0

                let whyLabel = UILabel()
                whyLabel.text = item.why_risky ?? item.explanation ?? ""
                whyLabel.font = AppTheme.font(size: 12.5)
                whyLabel.textColor = AppTheme.secondaryTextColor
                whyLabel.numberOfLines = 0

                let copy = UIStackView(arrangedSubviews: [obsLabel, whyLabel])
                copy.axis = .vertical
                copy.spacing = 4
                if let location = item.location?.trimmingCharacters(in: .whitespacesAndNewlines), !location.isEmpty {
                    let locationLabel = UILabel()
                    locationLabel.text = L10n.choose("Vị trí: \(location)", "Location: \(location)")
                    locationLabel.font = AppTheme.font(size: 11, weight: .medium)
                    locationLabel.textColor = AppTheme.primaryDarkColor
                    locationLabel.numberOfLines = 0
                    copy.insertArrangedSubview(locationLabel, at: 1)
                }
                let rowStack = UIStackView(arrangedSubviews: [numBadge, copy])
                rowStack.alignment = .top
                rowStack.spacing = 10
                rowStack.translatesAutoresizingMaskIntoConstraints = false
                row.addSubview(rowStack)
                NSLayoutConstraint.activate([
                    rowStack.topAnchor.constraint(equalTo: row.topAnchor, constant: 10),
                    rowStack.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 10),
                    rowStack.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -10),
                    rowStack.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -10)
                ])
                stack.addArrangedSubview(row)
            }
        } else {
            let prompt = UILabel()
            prompt.text = vision?.explanation_source == "rule_fallback"
                ? (result.imageModelAvailable
                    ? L10n.choose(
                        "AI thị giác chưa sẵn sàng. Kết quả hiện dựa trên ResNet18, OCR và các tín hiệu kiểm tra khác.",
                        "Vision AI is unavailable. This result uses ResNet18, OCR, and other checks."
                    )
                    : L10n.choose(
                        "AI thị giác chưa sẵn sàng. Kết quả hiện dựa trên OCR và các tín hiệu kiểm tra khác.",
                        "Vision AI is unavailable. This result uses OCR and other checks."
                    ))
                : L10n.choose(
                    "Bấm AI Hỏi để Scam Detector giải thích kết quả theo cách dễ hiểu hơn.",
                    "Tap AI Ask for Scam Detector to explain the result in simpler language."
                )
            prompt.font = AppTheme.font(size: 13)
            prompt.textColor = AppTheme.secondaryTextColor
            prompt.numberOfLines = 0
            stack.addArrangedSubview(prompt)
        }

        NSLayoutConstraint.activate([
            leftBar.topAnchor.constraint(equalTo: card.topAnchor),
            leftBar.bottomAnchor.constraint(equalTo: card.bottomAnchor),
            leftBar.leadingAnchor.constraint(equalTo: card.leadingAnchor),
            leftBar.widthAnchor.constraint(equalToConstant: 5),
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 16),
            stack.leadingAnchor.constraint(equalTo: leftBar.trailingAnchor, constant: 15),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -16),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -16)
        ])
        return card
    }

    /// Matches web `.scan-primary-action` ("WHAT TO DO NOW / BẠN NÊN LÀM GÌ").
    func makePrimaryActionCard() -> UIView {
        let card = CardView()
        card.backgroundColor = AppTheme.softColor
        card.layer.borderColor = AppTheme.primaryColor.withAlphaComponent(0.3).cgColor

        let checkCircle = UILabel()
        checkCircle.text = "✓"
        checkCircle.font = .systemFont(ofSize: 16, weight: .black)
        checkCircle.textColor = .white
        checkCircle.backgroundColor = AppTheme.primaryDarkColor
        checkCircle.textAlignment = .center
        checkCircle.layer.cornerRadius = 18
        checkCircle.clipsToBounds = true
        checkCircle.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            checkCircle.widthAnchor.constraint(equalToConstant: 36),
            checkCircle.heightAnchor.constraint(equalToConstant: 36)
        ])

        let kicker = UILabel()
        kicker.text = L10n.choose("BẠN NÊN LÀM GÌ", "WHAT TO DO NOW")
        kicker.font = AppTheme.font(size: 10, weight: .bold)
        kicker.textColor = AppTheme.primaryDarkColor

        let title = UILabel()
        title.text = L10n.choose("Cách xử lý an toàn", "Recommended safe action")
        title.font = AppTheme.font(size: 15, weight: .bold)
        title.textColor = AppTheme.titleColor
        title.numberOfLines = 0

        let body = UILabel()
        body.text = result.suggestedAction
        body.font = AppTheme.font(size: 13.5)
        body.textColor = AppTheme.titleColor
        body.numberOfLines = 0

        let copy = UIStackView(arrangedSubviews: [kicker, title, body])
        copy.axis = .vertical
        copy.spacing = 4
        let row = UIStackView(arrangedSubviews: [checkCircle, copy])
        row.alignment = .top
        row.spacing = 12
        row.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(row)
        NSLayoutConstraint.activate([
            row.topAnchor.constraint(equalTo: card.topAnchor, constant: 16),
            row.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 16),
            row.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -16),
            row.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -16)
        ])
        return card
    }

    @objc func openExplanationAssistant() {
        navigationController?.pushViewController(ExplanationAssistantViewController(result: result), animated: true)
    }

    var isImageResult: Bool { result.sourceType == "image" || (result.sourceType == nil && image != nil) }

    func makeInfo(_ title: String, _ text: String, symbol: String = "doc.text.magnifyingglass") -> InformationCardView {
        let card = InformationCardView(title: title, systemImageName: symbol)
        card.configure(text: text)
        return card
    }

    @objc func revealFeedbackEditor() {
        guard let editor = feedbackEditor, editor.isFirstResponder else { return }
        view.layoutIfNeeded()
        scrollView.scrollRectToVisible(editor.convert(editor.bounds, to: scrollView).insetBy(dx: 0, dy: -12), animated: true)
    }
}

private extension ScanResultViewController {
    @objc func shareResult() {
        do {
            let url = try ScanReport.export(result)
            let controller = UIActivityViewController(activityItems: [url], applicationActivities: nil)
            controller.popoverPresentationController?.barButtonItem = navigationItem.rightBarButtonItem
            controller.completionWithItemsHandler = { _, _, _, _ in try? FileManager.default.removeItem(at: url) }
            present(controller, animated: true)
        } catch { showErrorAlert(message: L10n.text("Không xuất được báo cáo PDF. Vui lòng thử lại.")) }
    }
}

private extension ScanResultViewController {
    /// Matches web `.scan-evidence-disclosure` displaying `analysis_breakdown.components` with fallback to individual scores.
    func makeEvidenceComponentsCard() -> UIView {
        let container = UIStackView()
        container.axis = .vertical
        container.spacing = 10

        let components = result.analysisBreakdown?.components ?? []
        if !components.isEmpty {
            for (index, component) in components.enumerated() {
                container.addArrangedSubview(makeBreakdownComponentView(index: index + 1, component: component))
            }
        } else {
            let textScore = result.extractedText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                ? L10n.choose("Không có văn bản đọc được", "No readable text")
                : "\(result.textRiskScore)/100"
            let phishScore = result.phishVNAvailable == true
                ? "\(result.phishVNURLRiskScore ?? 0)/100"
                : L10n.text("Chưa sẵn sàng")
            let safeBrowsing = result.safeBrowsing?.summary ?? L10n.text("Chưa có dữ liệu đối chiếu.")
            var sources = [
                (L10n.choose("Nội dung & OCR", "Content & OCR"), textScore, "text.viewfinder"),
                ("PhishVN", phishScore, "link"),
                ("Google Safe Browsing", safeBrowsing, "checkmark.shield")
            ]
            if result.imageModelAvailable {
                sources.append((L10n.choose("Mô hình ảnh", "Image model"), "\(result.imageModelScore)/100", "photo"))
            }
            if let vision = result.visionAnalysis, vision.available == true, let score = vision.risk_score {
                sources.append((L10n.choose("AI hiểu ngữ cảnh ảnh", "Image context AI"), "\(score)/100", "sparkles"))
            }
            for (title, value, symbol) in sources {
                container.addArrangedSubview(makeEvidenceRow(title: title, value: value, symbol: symbol))
            }
        }

        return DisclosureCardView(
            title: L10n.choose("Bằng chứng và giải thích", "Evidence and explanation"),
            symbol: "list.bullet.clipboard",
            body: container,
            expanded: true
        )
    }

    func makeBreakdownComponentView(index: Int, component: AnalysisComponent) -> UIView {
        let row = UIView()
        row.backgroundColor = AppTheme.fieldBackgroundColor
        row.layer.cornerRadius = 10
        row.layer.borderWidth = 1
        row.layer.borderColor = AppTheme.borderColor.cgColor
        row.clipsToBounds = true

        let level: RiskLevel = component.score >= 60 ? .dangerous : (component.score >= 25 ? .suspicious : .safe)
        let accentBar = UIView()
        accentBar.backgroundColor = AppTheme.borderColor(for: level)
        accentBar.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(accentBar)

        let numBadge = UILabel()
        numBadge.text = String(format: "%02d", index)
        numBadge.font = .monospacedDigitSystemFont(ofSize: 11, weight: .bold)
        numBadge.textColor = AppTheme.color(for: level)
        numBadge.backgroundColor = AppTheme.softBackgroundColor(for: level)
        numBadge.textAlignment = .center
        numBadge.layer.cornerRadius = 7
        numBadge.clipsToBounds = true
        numBadge.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            numBadge.widthAnchor.constraint(equalToConstant: 28),
            numBadge.heightAnchor.constraint(equalToConstant: 28)
        ])

        let titleLabel = UILabel()
        titleLabel.text = component.title
        titleLabel.font = AppTheme.font(size: 14, weight: .bold)
        titleLabel.textColor = AppTheme.titleColor
        titleLabel.numberOfLines = 0

        let statusText = [
            "\(component.score)/100",
            component.status_label
        ].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
        let pill = UILabel()
        pill.text = "  \(statusText)  "
        pill.font = AppTheme.font(size: 10.5, weight: .bold)
        pill.textColor = AppTheme.color(for: level)
        pill.backgroundColor = AppTheme.softBackgroundColor(for: level)
        pill.layer.cornerRadius = 6
        pill.clipsToBounds = true
        pill.setContentHuggingPriority(.required, for: .horizontal)

        let topBar = UIStackView(arrangedSubviews: [titleLabel, pill])
        topBar.alignment = .top
        topBar.spacing = 8

        let bodyStack = UIStackView(arrangedSubviews: [topBar])
        bodyStack.axis = .vertical
        bodyStack.spacing = 5

        if let summary = component.summary, !summary.isEmpty {
            let sumLabel = UILabel()
            sumLabel.text = summary
            sumLabel.font = AppTheme.font(size: 12.5)
            sumLabel.textColor = AppTheme.secondaryTextColor
            sumLabel.numberOfLines = 0
            bodyStack.addArrangedSubview(sumLabel)
        }
        if let findings = component.findings, !findings.isEmpty {
            let bulletText = findings.map { "• \($0)" }.joined(separator: "\n")
            let findingsLabel = UILabel()
            findingsLabel.text = bulletText
            findingsLabel.font = AppTheme.font(size: 12)
            findingsLabel.textColor = AppTheme.titleColor
            findingsLabel.numberOfLines = 0
            bodyStack.addArrangedSubview(findingsLabel)
        }

        let mainRow = UIStackView(arrangedSubviews: [numBadge, bodyStack])
        mainRow.alignment = .top
        mainRow.spacing = 10
        mainRow.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(mainRow)
        NSLayoutConstraint.activate([
            accentBar.topAnchor.constraint(equalTo: row.topAnchor),
            accentBar.bottomAnchor.constraint(equalTo: row.bottomAnchor),
            accentBar.leadingAnchor.constraint(equalTo: row.leadingAnchor),
            accentBar.widthAnchor.constraint(equalToConstant: 4),
            mainRow.topAnchor.constraint(equalTo: row.topAnchor, constant: 12),
            mainRow.leadingAnchor.constraint(equalTo: accentBar.trailingAnchor, constant: 10),
            mainRow.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -12),
            mainRow.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -12)
        ])
        return row
    }

    func makeEvidenceRow(title: String, value: String, symbol: String) -> UIView {
        let icon = UIImageView(image: UIImage(systemName: symbol))
        icon.tintColor = AppTheme.primaryColor
        icon.contentMode = .scaleAspectFit
        icon.widthAnchor.constraint(equalToConstant: 20).isActive = true
        icon.heightAnchor.constraint(equalTo: icon.widthAnchor).isActive = true
        icon.isAccessibilityElement = false

        let name = UILabel()
        name.text = title
        name.font = .preferredFont(forTextStyle: .subheadline)
        name.textColor = AppTheme.titleColor
        name.adjustsFontForContentSizeCategory = true
        name.numberOfLines = 0

        let detail = UILabel()
        detail.text = value
        detail.font = .preferredFont(forTextStyle: .footnote)
        detail.textColor = AppTheme.secondaryTextColor
        detail.adjustsFontForContentSizeCategory = true
        detail.numberOfLines = 0

        let text = UIStackView(arrangedSubviews: [name, detail])
        text.axis = .vertical
        text.spacing = 3
        let row = UIStackView(arrangedSubviews: [icon, text])
        row.alignment = .center
        row.spacing = 12
        row.isLayoutMarginsRelativeArrangement = true
        row.directionalLayoutMargins = .init(top: 10, leading: 12, bottom: 10, trailing: 12)
        row.backgroundColor = AppTheme.fieldBackgroundColor
        row.layer.cornerRadius = 10
        row.layer.cornerCurve = .continuous
        return row
    }
}
