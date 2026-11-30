import UIKit

final class RiskBadgeView: UIView {

    // MARK: - UI Components

    private let iconView = UIImageView()
    private let titleLabel = UILabel()
    private var currentLevel: RiskLevel = .safe

    // MARK: - Initialization

    override init(frame: CGRect) {
        super.init(frame: frame)
        setupUI()
        registerForTraitChanges([UITraitUserInterfaceStyle.self]) { (view: RiskBadgeView, _) in
            view.applyColors()
        }
    }

    required init?(coder: NSCoder) {
        fatalError("RiskBadgeView chỉ được sử dụng bằng code.")
    }

    // MARK: - Configuration

    func configure(level: RiskLevel) {
        currentLevel = level
        iconView.image = UIImage(systemName: level.systemImageName)
        titleLabel.text = level.displayName
        applyColors()
        accessibilityLabel = L10n.choose("Mức rủi ro: \(level.displayName)", "Risk level: \(level.displayName)")
    }

    private func applyColors() {
        let color = AppTheme.color(for: currentLevel)
        iconView.tintColor = color
        titleLabel.textColor = color
        backgroundColor = AppTheme.softBackgroundColor(for: currentLevel)
        layer.borderColor = AppTheme.borderColor(for: currentLevel).withAlphaComponent(0.35).resolvedColor(with: traitCollection).cgColor
    }
}

// MARK: - Setup UI

private extension RiskBadgeView {

    func setupUI() {
        layer.cornerRadius = 8
        layer.cornerCurve = .continuous
        layer.borderWidth = 1
        translatesAutoresizingMaskIntoConstraints = false

        iconView.contentMode = .scaleAspectFit
        iconView.translatesAutoresizingMaskIntoConstraints = false

        titleLabel.font = AppTheme.font(size: 12, weight: .bold, style: .caption1)
        titleLabel.adjustsFontForContentSizeCategory = true
        titleLabel.numberOfLines = 0
        titleLabel.setContentHuggingPriority(.required, for: .horizontal)
        titleLabel.setContentCompressionResistancePriority(.defaultHigh, for: .horizontal)
        titleLabel.translatesAutoresizingMaskIntoConstraints = false

        addSubviews(iconView, titleLabel)
        NSLayoutConstraint.activate([
            iconView.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 10),
            iconView.centerYAnchor.constraint(equalTo: centerYAnchor),
            iconView.widthAnchor.constraint(equalToConstant: 15),
            iconView.heightAnchor.constraint(equalToConstant: 15),

            titleLabel.leadingAnchor.constraint(equalTo: iconView.trailingAnchor, constant: 6),
            titleLabel.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -10),
            titleLabel.topAnchor.constraint(equalTo: topAnchor, constant: 6),
            titleLabel.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -6),
            heightAnchor.constraint(greaterThanOrEqualToConstant: 28)
        ])
    }
}
