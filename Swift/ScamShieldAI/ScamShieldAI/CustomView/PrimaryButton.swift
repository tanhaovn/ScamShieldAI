import UIKit

final class PrimaryButton: UIButton {

    // MARK: - UI Components

    private let activityIndicator = UIActivityIndicatorView(style: .medium)
    private let shimmerLayer = CAGradientLayer()

    // MARK: - Properties

    private var normalTitle: String?
    private var enabledBeforeLoading = true

    var isLoading = false {
        didSet {
            guard oldValue != isLoading else { return }
            if isLoading { enabledBeforeLoading = isEnabled }
            updateLoadingState()
        }
    }

    override var isEnabled: Bool {
        didSet {
            updateShimmer()
        }
    }

    // MARK: - Initialization

    override init(frame: CGRect) {
        super.init(frame: frame)
        configureAppearance()
        NotificationCenter.default.addObserver(
            self, selector: #selector(updateShimmer),
            name: UIAccessibility.reduceMotionStatusDidChangeNotification, object: nil
        )
        NotificationCenter.default.addObserver(
            self, selector: #selector(updateShimmer),
            name: UIApplication.didBecomeActiveNotification, object: nil
        )
    }

    required init?(coder: NSCoder) {
        fatalError("PrimaryButton chỉ được sử dụng bằng code.")
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        updateShimmer()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        shimmerLayer.frame = bounds
        shimmerLayer.cornerRadius = layer.cornerRadius
        updateShimmer()
    }

    // MARK: - Configuration

    func setPrimaryTitle(_ title: String) {
        normalTitle = title
        setTitle(isLoading ? nil : title, for: .normal)
        accessibilityLabel = title
    }
}

// MARK: - Setup UI

private extension PrimaryButton {

    func configureAppearance() {
        translatesAutoresizingMaskIntoConstraints = false
        backgroundColor = AppTheme.primaryColor
        setTitleColor(.white, for: .normal)
        titleLabel?.font = UIFontMetrics(forTextStyle: .headline).scaledFont(for: .systemFont(ofSize: 15, weight: .bold))
        titleLabel?.adjustsFontForContentSizeCategory = true
        titleLabel?.numberOfLines = 0
        titleLabel?.textAlignment = .center
        titleLabel?.minimumScaleFactor = 0.85
        layer.cornerRadius = 10
        layer.cornerCurve = .continuous
        layer.shadowColor = AppTheme.primaryDarkColor.cgColor
        layer.shadowOpacity = 0.22
        layer.shadowRadius = 12
        layer.shadowOffset = CGSize(width: 0, height: 5)
        clipsToBounds = false

        shimmerLayer.colors = [
            UIColor.clear.cgColor,
            UIColor.white.withAlphaComponent(0.18).cgColor,
            UIColor.clear.cgColor
        ]
        shimmerLayer.startPoint = CGPoint(x: 0, y: 0.3)
        shimmerLayer.endPoint = CGPoint(x: 1, y: 0.7)
        shimmerLayer.locations = [-0.4, -0.2, 0.0]
        shimmerLayer.masksToBounds = true
        layer.addSublayer(shimmerLayer)

        addTarget(self, action: #selector(animatePressDown), for: .touchDown)
        addTarget(
            self,
            action: #selector(animatePressUp),
            for: [.touchUpInside, .touchUpOutside, .touchCancel, .touchDragExit]
        )

        activityIndicator.color = .white
        activityIndicator.hidesWhenStopped = true
        activityIndicator.translatesAutoresizingMaskIntoConstraints = false
        addSubview(activityIndicator)

        NSLayoutConstraint.activate([
            heightAnchor.constraint(greaterThanOrEqualToConstant: 50),
            activityIndicator.centerXAnchor.constraint(equalTo: centerXAnchor),
            activityIndicator.centerYAnchor.constraint(equalTo: centerYAnchor)
        ])
    }

    @objc func updateShimmer() {
        shimmerLayer.removeAllAnimations()
        guard window != nil, isEnabled, !isLoading,
              !UIAccessibility.isReduceMotionEnabled,
              UIApplication.shared.applicationState != .background else {
            shimmerLayer.isHidden = true
            return
        }
        shimmerLayer.isHidden = false
        let anim = CABasicAnimation(keyPath: "locations")
        anim.fromValue = [-0.4, -0.2, 0.0]
        anim.toValue = [1.0, 1.2, 1.4]
        anim.duration = 2.8
        anim.repeatCount = .infinity
        anim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        shimmerLayer.add(anim, forKey: "shimmerSweep")
    }

    func updateLoadingState() {
        isEnabled = isLoading ? false : enabledBeforeLoading
        transform = .identity
        accessibilityValue = isLoading ? L10n.text("Đang xử lý") : nil
        setTitle(isLoading ? nil : normalTitle, for: .normal)
        updateShimmer()

        if isLoading {
            activityIndicator.startAnimating()
        } else {
            activityIndicator.stopAnimating()
        }
    }

    @objc func animatePressDown() {
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        UIView.animate(withDuration: 0.1, delay: 0, options: [.allowUserInteraction]) {
            self.transform = CGAffineTransform(scaleX: 0.975, y: 0.975)
        }
    }

    @objc func animatePressUp() {
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        UIView.animate(
            withDuration: 0.32,
            delay: 0,
            usingSpringWithDamping: 0.65,
            initialSpringVelocity: 0.4,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.transform = .identity
        }
    }
}
