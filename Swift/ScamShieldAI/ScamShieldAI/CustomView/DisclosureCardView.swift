import UIKit

final class DisclosureCardView: CardView {
    private let toggle = UIButton(type: .system)
    private let body: UIView
    private var isExpanded: Bool

    init(title: String, symbol: String, body: UIView, expanded: Bool = false) {
        self.body = body
        self.isExpanded = expanded
        super.init(frame: .zero)
        var config = UIButton.Configuration.plain()
        config.title = title
        config.image = UIImage(systemName: symbol)
        config.imagePadding = 10
        config.baseForegroundColor = AppTheme.titleColor
        config.contentInsets = .init(top: 14, leading: 14, bottom: 14, trailing: 8)
        config.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { attributes in
            var updated = attributes
            updated.font = AppTheme.font(size: 15, weight: .bold, style: .headline)
            return updated
        }
        toggle.configuration = config
        toggle.tintColor = AppTheme.primaryColor
        toggle.contentHorizontalAlignment = .leading
        toggle.titleLabel?.numberOfLines = 0
        toggle.addTarget(self, action: #selector(toggleExpansion), for: .touchUpInside)

        let chevron = UIButton(type: .system)
        chevron.tintColor = AppTheme.primaryDarkColor
        chevron.backgroundColor = AppTheme.softColor
        chevron.layer.cornerRadius = 14
        chevron.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            chevron.widthAnchor.constraint(equalToConstant: 28),
            chevron.heightAnchor.constraint(equalToConstant: 28)
        ])
        chevron.isAccessibilityElement = false
        chevron.addTarget(self, action: #selector(toggleExpansion), for: .touchUpInside)

        let header = UIStackView(arrangedSubviews: [toggle, chevron])
        header.alignment = .center
        header.isLayoutMarginsRelativeArrangement = true
        header.directionalLayoutMargins = .init(top: 0, leading: 0, bottom: 0, trailing: 10)

        let stack = UIStackView(arrangedSubviews: [header, body])
        stack.axis = .vertical
        stack.spacing = 4
        stack.isLayoutMarginsRelativeArrangement = true
        stack.directionalLayoutMargins = .init(top: 4, leading: 6, bottom: 8, trailing: 6)
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: topAnchor),
            stack.leadingAnchor.constraint(equalTo: leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: trailingAnchor),
            stack.bottomAnchor.constraint(equalTo: bottomAnchor),
            toggle.heightAnchor.constraint(greaterThanOrEqualToConstant: 46)
        ])
        chevronView = chevron
        updateVisibility()
    }

    private weak var chevronView: UIButton?

    required init?(coder: NSCoder) {
        fatalError("Use init(title:symbol:body:expanded:)")
    }

    @objc private func toggleExpansion() {
        isExpanded.toggle()
        updateVisibility()
    }

    private func updateVisibility() {
        body.isHidden = !isExpanded
        let image = UIImage(systemName: isExpanded ? "chevron.up" : "chevron.down",
                            withConfiguration: UIImage.SymbolConfiguration(pointSize: 11, weight: .bold))
        chevronView?.setImage(image, for: .normal)
        toggle.accessibilityValue = isExpanded ? L10n.choose("Đang mở", "Expanded") : L10n.choose("Đang đóng", "Collapsed")
    }
}
