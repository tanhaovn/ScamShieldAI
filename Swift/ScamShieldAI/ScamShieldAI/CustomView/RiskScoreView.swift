import UIKit

/// A compact score ring matching web `.scan-result-score` (`RỦI RO` / `RISK` + `score` / `/100`).
final class RiskScoreView: UIView {
    private let trackLayer = CAShapeLayer()
    private let progressLayer = CAShapeLayer()
    private let riskCaptionLabel = UILabel()
    private let scoreLabel = UILabel()
    private var tint = AppTheme.safeColor

    override init(frame: CGRect) {
        super.init(frame: frame)
        isAccessibilityElement = true

        for ring in [trackLayer, progressLayer] {
            ring.fillColor = UIColor.clear.cgColor
            ring.lineWidth = 6.5
            ring.lineCap = .round
            layer.addSublayer(ring)
        }
        riskCaptionLabel.text = L10n.choose("RỦI RO", "RISK")
        riskCaptionLabel.font = .systemFont(ofSize: 8.5, weight: .heavy)
        riskCaptionLabel.textAlignment = .center
        riskCaptionLabel.textColor = AppTheme.secondaryTextColor
        riskCaptionLabel.isAccessibilityElement = false

        scoreLabel.font = .monospacedDigitSystemFont(ofSize: 27, weight: .bold)
        scoreLabel.textAlignment = .center
        scoreLabel.isAccessibilityElement = false

        let denominator = UILabel()
        denominator.text = "/100"
        denominator.font = .monospacedDigitSystemFont(ofSize: 10, weight: .semibold)
        denominator.textAlignment = .center
        denominator.textColor = AppTheme.secondaryTextColor
        denominator.isAccessibilityElement = false

        let stack = UIStackView(arrangedSubviews: [riskCaptionLabel, scoreLabel, denominator])
        stack.axis = .vertical
        stack.spacing = -1
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            widthAnchor.constraint(equalToConstant: 92),
            heightAnchor.constraint(equalTo: widthAnchor),
            stack.centerXAnchor.constraint(equalTo: centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: centerYAnchor)
        ])
        registerForTraitChanges([UITraitUserInterfaceStyle.self]) { (view: RiskScoreView, _) in
            view.updateColors()
        }
    }

    required init?(coder: NSCoder) {
        fatalError("Use init(frame:)")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let path = UIBezierPath(
            arcCenter: CGPoint(x: bounds.midX, y: bounds.midY),
            radius: max(0, min(bounds.width, bounds.height) / 2 - 5),
            startAngle: -.pi / 2,
            endAngle: .pi * 1.5,
            clockwise: true
        )
        trackLayer.path = path.cgPath
        progressLayer.path = path.cgPath
    }

    func configure(level: RiskLevel, finalScore: Int) {
        tint = AppTheme.color(for: level)
        riskCaptionLabel.text = L10n.choose("RỦI RO", "RISK")
        updateColors()
        accessibilityLabel = L10n.choose("Điểm rủi ro: \(finalScore) trên 100", "Risk score: \(finalScore) out of 100")
    }

    func display(score: Int, progress: Float) {
        scoreLabel.text = "\(score)"
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        progressLayer.strokeEnd = CGFloat(progress)
        CATransaction.commit()
    }

    private func updateColors() {
        let resolved = tint.resolvedColor(with: traitCollection)
        scoreLabel.textColor = tint
        trackLayer.strokeColor = AppTheme.borderColor.resolvedColor(with: traitCollection).cgColor
        progressLayer.strokeColor = resolved.cgColor
    }
}
