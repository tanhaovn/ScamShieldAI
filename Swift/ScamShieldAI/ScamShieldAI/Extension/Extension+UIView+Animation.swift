import UIKit

// MARK: - Reusable Animations

extension UIView {

    func animateFadeAndSlideIn(
        delay: TimeInterval = 0,
        distance: CGFloat = 12
    ) {
        guard !UIAccessibility.isReduceMotionEnabled else {
            alpha = 1
            transform = .identity
            return
        }

        alpha = 0
        transform = CGAffineTransform(translationX: 0, y: distance).scaledBy(x: 0.985, y: 0.985)

        UIView.animate(
            withDuration: 0.52,
            delay: delay,
            usingSpringWithDamping: 0.82,
            initialSpringVelocity: 0.35,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.alpha = 1
            self.transform = .identity
        }
    }

    func animatePop() {
        guard !UIAccessibility.isReduceMotionEnabled else {
            alpha = 1
            transform = .identity
            return
        }

        transform = CGAffineTransform(scaleX: 0.95, y: 0.95)
        alpha = 0.85

        UIView.animate(
            withDuration: 0.36,
            delay: 0,
            usingSpringWithDamping: 0.68,
            initialSpringVelocity: 0.45,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.transform = .identity
            self.alpha = 1
        }
    }

    func animateShake() {
        guard !UIAccessibility.isReduceMotionEnabled else { return }

        let animation = CAKeyframeAnimation(keyPath: "transform.translation.x")
        animation.values = [0, -5, 4, -3, 2, 0]
        animation.duration = 0.26
        animation.timingFunction = CAMediaTimingFunction(name: .easeOut)
        layer.add(animation, forKey: "shake")
    }

    /// Pulsing live indicator dot matching the web `.console-live i` / `protectionDotBlink` animation.
    func startPulseDotAnimation() {
        layer.removeAnimation(forKey: "livePulse")
        guard !UIAccessibility.isReduceMotionEnabled else { return }

        let scale = CABasicAnimation(keyPath: "transform.scale")
        scale.fromValue = 0.82
        scale.toValue = 1.28

        let opacity = CABasicAnimation(keyPath: "opacity")
        opacity.fromValue = 0.5
        opacity.toValue = 1.0

        let group = CAAnimationGroup()
        group.animations = [scale, opacity]
        group.duration = 1.1
        group.autoreverses = true
        group.repeatCount = .infinity
        group.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        layer.add(group, forKey: "livePulse")
    }

    /// Gentle vertical floating animation for decorative icons and badges.
    func startGentleFloatAnimation(amplitude: CGFloat = 4, duration: TimeInterval = 2.2, delay: TimeInterval = 0) {
        layer.removeAnimation(forKey: "gentleFloat")
        guard !UIAccessibility.isReduceMotionEnabled else { return }

        let float = CABasicAnimation(keyPath: "transform.translation.y")
        float.fromValue = amplitude
        float.toValue = -amplitude
        float.duration = duration
        float.beginTime = CACurrentMediaTime() + delay
        float.autoreverses = true
        float.repeatCount = .infinity
        float.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        layer.add(float, forKey: "gentleFloat")
    }
}

// MARK: - Button Press Feedback

extension UIButton {

    /// Thêm cảm giác nhấn đàn hồi (spring press) cho các nút và thẻ tương tác.
    func enableSoftPressAnimation() {
        addTarget(self, action: #selector(appPressDown), for: .touchDown)
        addTarget(
            self,
            action: #selector(appPressUp),
            for: [.touchUpInside, .touchUpOutside, .touchCancel, .touchDragExit]
        )
    }

    @objc private func appPressDown() {
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        UIView.animate(withDuration: 0.12, delay: 0, options: [.allowUserInteraction, .curveEaseOut]) {
            self.transform = CGAffineTransform(scaleX: 0.968, y: 0.968)
            self.alpha = 0.94
        }
    }

    @objc private func appPressUp() {
        guard !UIAccessibility.isReduceMotionEnabled else { return }
        UIView.animate(
            withDuration: 0.34,
            delay: 0,
            usingSpringWithDamping: 0.65,
            initialSpringVelocity: 0.4,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.transform = .identity
            self.alpha = 1
        }
    }
}
