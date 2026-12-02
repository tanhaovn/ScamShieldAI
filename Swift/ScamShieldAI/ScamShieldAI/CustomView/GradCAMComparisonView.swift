import UIKit

final class GradCAMComparisonView: CardView {
    init(result: ScanResult, originalImage: UIImage?) {
        super.init(frame: .zero)

        let kicker = label("PYTORCH GRAD-CAM · RESNET18", style: .caption2, color: AppTheme.primaryDarkColor)
        kicker.font = AppTheme.font(size: 10, weight: .bold, style: .caption2)

        let title = label(L10n.choose("Vì sao mô hình ảnh đưa ra dự đoán này?",
                                     "Why did the image model make this prediction?"),
                          style: .headline, color: AppTheme.titleColor)
        title.font = AppTheme.font(size: 16, weight: .bold, style: .headline)
        title.accessibilityTraits = .header
        let stack = UIStackView(arrangedSubviews: [kicker, title])
        stack.axis = .vertical
        stack.spacing = 10
        stack.setCustomSpacing(4, after: kicker)
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: topAnchor, constant: 16),
            stack.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 16),
            stack.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -16),
            stack.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -16)
        ])

        guard let gradCAM = result.imageGradCAM, gradCAM.available == true,
              let path = gradCAM.image_url, let heatmapURL = Constants.mediaURL(from: path) else {
            let unavailableBox = UIView()
            unavailableBox.backgroundColor = AppTheme.fieldBackgroundColor
            unavailableBox.layer.cornerRadius = 8
            unavailableBox.layer.borderWidth = 1
            unavailableBox.layer.borderColor = AppTheme.borderColor.cgColor

            let unavailableTitle = label(
                L10n.choose("Chưa tạo được bản đồ Grad-CAM cho lần kiểm tra này", "No Grad-CAM map is available for this check"),
                style: .subheadline,
                color: AppTheme.titleColor
            )
            unavailableTitle.font = AppTheme.font(size: 13.5, weight: .semibold)
            let unavailableNote = label(
                gradCAMNote(result) ?? L10n.choose("Model ResNet18 hoặc thư viện Grad-CAM chưa sẵn sàng.", "The ResNet18 image model or Grad-CAM dependency was unavailable."),
                style: .footnote,
                color: AppTheme.secondaryTextColor
            )
            let inner = UIStackView(arrangedSubviews: [unavailableTitle, unavailableNote])
            inner.axis = .vertical
            inner.spacing = 4
            inner.translatesAutoresizingMaskIntoConstraints = false
            unavailableBox.addSubview(inner)
            NSLayoutConstraint.activate([
                inner.topAnchor.constraint(equalTo: unavailableBox.topAnchor, constant: 12),
                inner.leadingAnchor.constraint(equalTo: unavailableBox.leadingAnchor, constant: 12),
                inner.trailingAnchor.constraint(equalTo: unavailableBox.trailingAnchor, constant: -12),
                inner.bottomAnchor.constraint(equalTo: unavailableBox.bottomAnchor, constant: -12)
            ])
            stack.addArrangedSubview(unavailableBox)
            return
        }

        let target = gradCAM.target_class ?? result.imageModelLabel
        let classification: String
        switch target {
        case "phishing": classification = L10n.choose("Phishing / giả mạo", "Phishing")
        case "legitimate": classification = L10n.choose("Hợp lệ", "Legitimate")
        default: classification = L10n.choose("Chưa có kết quả", "Unavailable")
        }
        let score = (gradCAM.target_score ?? 0).clampedRiskPercent
        let badge = UILabel()
        badge.text = "  \(classification) · \(score)%  "
        badge.font = AppTheme.font(size: 11, weight: .bold)
        badge.textColor = target == "phishing" ? AppTheme.suspiciousColor : AppTheme.primaryDarkColor
        badge.backgroundColor = target == "phishing" ? AppTheme.suspiciousSoftColor : AppTheme.softColor
        badge.layer.cornerRadius = 6
        badge.clipsToBounds = true
        let badgeRow = UIStackView(arrangedSubviews: [badge, UIView()])
        stack.addArrangedSubview(badgeRow)

        var figures: [UIView] = []
        let originalURL = Constants.mediaURL(from: result.imageURL)
        if originalImage != nil || originalURL != nil {
            figures.append(figure(caption: L10n.choose("Ảnh gốc của lần kiểm tra này", "Image submitted for this check"), image: originalImage, url: originalURL))
        }
        figures.append(figure(caption: L10n.choose("Grad-CAM giải thích lớp: \(classification)", "Grad-CAM for class: \(classification)"), image: nil, url: heatmapURL))
        let images = UIStackView(arrangedSubviews: figures)
        images.distribution = .fillEqually
        images.alignment = .top
        images.spacing = 10
        stack.addArrangedSubview(images)
        let adapt: (UIStackView) -> Void = { row in
            let largeText = row.traitCollection.preferredContentSizeCategory.isAccessibilityCategory
            row.axis = largeText ? .vertical : .horizontal
            row.alignment = largeText ? .fill : .top
            row.distribution = largeText ? .fill : .fillEqually
        }
        adapt(images)
        images.registerForTraitChanges([UITraitPreferredContentSizeCategory.self]) { (row: UIStackView, _) in adapt(row) }

        stack.addArrangedSubview(label(L10n.choose("Ít tác động (màu lạnh)  →  Tác động mạnh (màu nóng)",
                                                  "Lower contribution (cool)  →  Higher contribution (warm)"),
                                      style: .caption1))
        if let regions = gradCAM.focus_regions, !regions.isEmpty {
            stack.addArrangedSubview(label(
                L10n.choose("Vùng model chú ý nhiều: \(regions.joined(separator: "; "))",
                            "Strongest model attention: \(regions.joined(separator: "; "))"),
                style: .footnote
            ))
        }
        stack.addArrangedSubview(label(
            result.visionAnalysis?.gradcam_used == true
                ? L10n.choose("Ảnh gốc và bản đồ nhiệt đã được gửi vào AI thị giác. Vùng sáng không tự chứng minh lừa đảo.",
                              "Both images were sent to vision AI. Bright regions alone do not prove fraud.")
                : L10n.choose("Bản đồ nhiệt giải thích dự đoán của ResNet18; AI thị giác chưa sử dụng bản đồ này.",
                              "This heatmap explains the ResNet18 prediction; vision AI has not used it."),
            style: .footnote
        ))
    }

    required init?(coder: NSCoder) { fatalError("Use init(result:originalImage:)") }

    private func gradCAMNote(_ result: ScanResult) -> String? {
        guard let note = result.imageGradCAM?.note, !note.isEmpty else { return nil }
        let summary = note.components(separatedBy: "Chi tiết:").first ?? ""
        guard !summary.contains("\n"), !summary.contains("/") else { return nil }
        return summary.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func figure(caption: String, image: UIImage?, url: URL?) -> UIView {
        let preview = RemoteImageView()
        preview.backgroundColor = AppTheme.fieldBackgroundColor
        preview.tintColor = AppTheme.secondaryTextColor
        preview.contentMode = .scaleAspectFit
        preview.layer.cornerRadius = 8
        preview.layer.borderWidth = 1
        preview.layer.borderColor = AppTheme.borderColor.cgColor
        preview.clipsToBounds = true
        preview.setContentHuggingPriority(.defaultLow, for: .horizontal)
        preview.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        let ratio = preview.heightAnchor.constraint(equalTo: preview.widthAnchor)
        ratio.priority = .defaultHigh
        ratio.isActive = true
        preview.heightAnchor.constraint(lessThanOrEqualToConstant: 230).isActive = true

        let text = label(caption, style: .caption1, color: AppTheme.secondaryTextColor)
        let stack = UIStackView(arrangedSubviews: [preview, text])
        stack.axis = .vertical
        stack.spacing = 6
        if let image {
            preview.image = image
        } else {
            preview.load(url: url, placeholder: nil) { [weak preview, weak text] success in
                guard !success else { return }
                preview?.isHidden = true
                text?.text = caption + " · " + L10n.choose("Không tải được ảnh", "Image unavailable")
            }
        }
        return stack
    }

    private func label(_ text: String, style: UIFont.TextStyle, color: UIColor = AppTheme.secondaryTextColor) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = .preferredFont(forTextStyle: style)
        label.adjustsFontForContentSizeCategory = true
        label.textColor = color
        label.numberOfLines = 0
        return label
    }
}

private extension Double {
    var clampedRiskPercent: Int { isFinite ? Int(min(max(self, 0), 100).rounded()) : 0 }
}
