import AVFoundation
import CoreImage
import UIKit

/// Renders the animated 3D Safety Eye from the web hero (`hero-safety-eye.mp4` + `HeroSafetyEye` poster),
/// complete with transparent chroma-key background removal, pulsing orbit rings, conic sweep, and floating tags.
final class HeroSafetyEyeView: UIView {

    // MARK: - Shared GPU Context

    private static let ciContext = CIContext(options: [
        .useSoftwareRenderer: false,
        .cacheIntermediates: false
    ])

    // MARK: - UI & Layers

    private let auraLayer = CAGradientLayer()
    private let sweepLayer = CAGradientLayer()
    private let sweepMask = CAShapeLayer()
    private let orbitLayers = (0..<3).map { _ in CAShapeLayer() }

    private let eyeContainer = UIView()
    private let eyeImageView = UIImageView()
    private let tagViews: [UIView] = [
        HeroSafetyEyeView.makeTag(title: "AI"),
        HeroSafetyEyeView.makeTag(title: "URL"),
        HeroSafetyEyeView.makeTag(title: "OCR")
    ]
    private let badgeView = UIView()
    private let badgeLabel = UILabel()

    // MARK: - Video Playback

    private var queuePlayer: AVQueuePlayer?
    private var playerLooper: AVPlayerLooper?
    private var videoOutput: AVPlayerItemVideoOutput?
    private var displayLink: CADisplayLink?

    // MARK: - Initialization

    override init(frame: CGRect) {
        super.init(frame: frame)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        setupLayers()
        setupVideoPlayer()
        NotificationCenter.default.addObserver(
            self, selector: #selector(updateMotion),
            name: UIAccessibility.reduceMotionStatusDidChangeNotification, object: nil
        )
        NotificationCenter.default.addObserver(
            self, selector: #selector(updateMotion),
            name: UIApplication.didBecomeActiveNotification, object: nil
        )
        NotificationCenter.default.addObserver(
            self, selector: #selector(stopMotion),
            name: UIApplication.willResignActiveNotification, object: nil
        )
    }

    required init?(coder: NSCoder) {
        fatalError("HeroSafetyEyeView chỉ được khởi tạo bằng code.")
    }

    deinit {
        displayLink?.invalidate()
        queuePlayer?.pause()
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - Public API

    func configure(summaryText: String) {
        badgeLabel.text = summaryText
    }

    // MARK: - Lifecycle

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if window != nil {
            updateMotion()
        } else {
            stopMotion()
        }
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        CATransaction.begin()
        CATransaction.setDisableActions(true)

        let size = min(bounds.width, bounds.height)
        let center = CGPoint(x: bounds.midX, y: bounds.midY - 6)
        let circleRect = CGRect(
            x: center.x - size * 0.48,
            y: center.y - size * 0.48,
            width: size * 0.96,
            height: size * 0.96
        )

        auraLayer.frame = circleRect.insetBy(dx: -8, dy: -8)
        auraLayer.cornerRadius = auraLayer.bounds.width / 2

        sweepLayer.bounds = CGRect(origin: .zero, size: circleRect.size)
        sweepLayer.position = center
        sweepMask.path = UIBezierPath(ovalIn: sweepLayer.bounds).cgPath

        let scales: [CGFloat] = [0.96, 0.76, 0.56]
        for (index, orbit) in orbitLayers.enumerated() {
            let orbitSize = size * scales[index]
            orbit.bounds = CGRect(x: 0, y: 0, width: orbitSize, height: orbitSize)
            orbit.position = center
            orbit.path = UIBezierPath(ovalIn: orbit.bounds).cgPath
        }

        let eyeWidth = size * 0.86
        let eyeHeight = eyeWidth * (360.0 / 440.0)
        eyeContainer.bounds = CGRect(x: 0, y: 0, width: eyeWidth, height: eyeHeight)
        eyeContainer.center = center
        eyeImageView.frame = eyeContainer.bounds

        // Position floating AI / URL / OCR tags around the eye
        let tagOffsets: [(CGFloat, CGFloat)] = [
            (0.32, -0.34),
            (0.36, 0.16),
            (-0.33, 0.24)
        ]
        for (index, tag) in tagViews.enumerated() {
            let targetSize = tag.systemLayoutSizeFitting(UIView.layoutFittingCompressedSize)
            tag.bounds = CGRect(origin: .zero, size: CGSize(width: max(36, targetSize.width), height: max(20, targetSize.height)))
            tag.center = CGPoint(
                x: center.x + size * tagOffsets[index].0,
                y: center.y + size * tagOffsets[index].1
            )
        }

        CATransaction.commit()
    }
}

// MARK: - Setup Layers & Subviews

private extension HeroSafetyEyeView {

    func setupLayers() {
        auraLayer.type = .radial
        auraLayer.startPoint = CGPoint(x: 0.5, y: 0.5)
        auraLayer.endPoint = CGPoint(x: 1, y: 1)
        auraLayer.colors = [
            UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 0.30).cgColor,
            UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 0.08).cgColor,
            UIColor.clear.cgColor
        ]
        auraLayer.locations = [0, 0.55, 1]
        layer.addSublayer(auraLayer)

        sweepLayer.type = .conic
        sweepLayer.startPoint = CGPoint(x: 0.5, y: 0.5)
        sweepLayer.endPoint = CGPoint(x: 0.5, y: 0)
        sweepLayer.colors = [
            UIColor.clear.cgColor,
            UIColor.clear.cgColor,
            AppTheme.mintColor.withAlphaComponent(0.24).cgColor,
            UIColor.clear.cgColor
        ]
        sweepLayer.locations = [0, 0.72, 0.98, 1]
        sweepLayer.mask = sweepMask
        layer.addSublayer(sweepLayer)

        for orbit in orbitLayers {
            orbit.fillColor = UIColor.clear.cgColor
            orbit.strokeColor = AppTheme.mintColor.withAlphaComponent(0.24).cgColor
            orbit.lineWidth = 1
            layer.addSublayer(orbit)
        }

        eyeImageView.image = UIImage(named: "HeroSafetyEye")
        eyeImageView.contentMode = .scaleAspectFit
        eyeContainer.layer.shadowColor = UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 1).cgColor
        eyeContainer.layer.shadowOpacity = 0.42
        eyeContainer.layer.shadowRadius = 16
        eyeContainer.layer.shadowOffset = CGSize(width: 0, height: 6)
        eyeContainer.addSubview(eyeImageView)
        addSubview(eyeContainer)

        tagViews.forEach(addSubview)

        badgeView.backgroundColor = UIColor(red: 0.02, green: 0.15, blue: 0.16, alpha: 0.82)
        badgeView.layer.cornerRadius = 8
        badgeView.layer.borderWidth = 1
        badgeView.layer.borderColor = AppTheme.mintColor.withAlphaComponent(0.25).cgColor
        badgeView.translatesAutoresizingMaskIntoConstraints = false

        let dot = UIView()
        dot.backgroundColor = UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 1)
        dot.layer.cornerRadius = 3
        dot.layer.shadowColor = dot.backgroundColor?.cgColor
        dot.layer.shadowOpacity = 0.9
        dot.layer.shadowRadius = 4
        dot.layer.shadowOffset = .zero
        dot.translatesAutoresizingMaskIntoConstraints = false

        badgeLabel.text = "AI · OCR · URL"
        badgeLabel.font = .monospacedDigitSystemFont(ofSize: 10, weight: .bold)
        badgeLabel.textColor = AppTheme.mintColor
        badgeLabel.translatesAutoresizingMaskIntoConstraints = false

        badgeView.addSubviews(dot, badgeLabel)
        addSubview(badgeView)

        NSLayoutConstraint.activate([
            dot.widthAnchor.constraint(equalToConstant: 6),
            dot.heightAnchor.constraint(equalToConstant: 6),
            dot.leadingAnchor.constraint(equalTo: badgeView.leadingAnchor, constant: 8),
            dot.centerYAnchor.constraint(equalTo: badgeView.centerYAnchor),
            badgeLabel.leadingAnchor.constraint(equalTo: dot.trailingAnchor, constant: 5),
            badgeLabel.trailingAnchor.constraint(equalTo: badgeView.trailingAnchor, constant: -8),
            badgeLabel.topAnchor.constraint(equalTo: badgeView.topAnchor, constant: 4),
            badgeLabel.bottomAnchor.constraint(equalTo: badgeView.bottomAnchor, constant: -4),
            badgeView.centerXAnchor.constraint(equalTo: centerXAnchor),
            badgeView.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -2)
        ])
    }

    static func makeTag(title: String) -> UIView {
        let container = UIView()
        // The tag is sized and positioned manually in layoutSubviews. Without
        // this, fitting its content briefly adds a required 0×0 autoresizing
        // constraint and conflicts with the label and dot insets.
        container.translatesAutoresizingMaskIntoConstraints = false
        container.backgroundColor = UIColor(red: 0.02, green: 0.15, blue: 0.16, alpha: 0.85)
        container.layer.cornerRadius = 6
        container.layer.borderWidth = 1
        container.layer.borderColor = AppTheme.mintColor.withAlphaComponent(0.28).cgColor
        container.layer.shadowColor = UIColor.black.cgColor
        container.layer.shadowOpacity = 0.2
        container.layer.shadowRadius = 6
        container.layer.shadowOffset = CGSize(width: 0, height: 3)

        let dot = UIView()
        dot.backgroundColor = UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 1)
        dot.layer.cornerRadius = 2.5
        dot.translatesAutoresizingMaskIntoConstraints = false

        let label = UILabel()
        label.text = title
        label.font = .systemFont(ofSize: 9, weight: .heavy)
        label.textColor = UIColor(red: 0.81, green: 1.0, blue: 0.94, alpha: 1)
        label.translatesAutoresizingMaskIntoConstraints = false

        container.addSubviews(dot, label)
        NSLayoutConstraint.activate([
            dot.widthAnchor.constraint(equalToConstant: 5),
            dot.heightAnchor.constraint(equalToConstant: 5),
            dot.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: 6),
            dot.centerYAnchor.constraint(equalTo: container.centerYAnchor),
            label.leadingAnchor.constraint(equalTo: dot.trailingAnchor, constant: 4),
            label.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: -6),
            label.topAnchor.constraint(equalTo: container.topAnchor, constant: 3),
            label.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -3)
        ])
        return container
    }
}

// MARK: - Video & Chroma-Key Rendering

private extension HeroSafetyEyeView {

    func setupVideoPlayer() {
        // Rendering and chroma-keying every video frame on the UI thread causes
        // visible scroll and keyboard stalls on iPhone. Keep the poster and the
        // inexpensive Core Animation effects there; larger devices may play video.
        guard UIDevice.current.userInterfaceIdiom != .phone else { return }
        try? AVAudioSession.sharedInstance().setCategory(.ambient, options: [.mixWithOthers])
        guard let url = Bundle.main.url(forResource: "hero-safety-eye", withExtension: "mp4") else { return }

        let asset = AVURLAsset(url: url)
        let item = AVPlayerItem(asset: asset)
        let output = AVPlayerItemVideoOutput(pixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA
        ])
        item.add(output)

        let player = AVQueuePlayer()
        player.isMuted = true
        player.preventsDisplaySleepDuringVideoPlayback = false
        let looper = AVPlayerLooper(player: player, templateItem: item)

        self.videoOutput = output
        self.queuePlayer = player
        self.playerLooper = looper
    }

    @objc func renderVideoFrame(_ link: CADisplayLink) {
        guard let currentItem = queuePlayer?.currentItem else { return }
        if currentItem.outputs.isEmpty, let videoOutput {
            currentItem.add(videoOutput)
        }
        guard let output = currentItem.outputs.first as? AVPlayerItemVideoOutput else { return }
        let itemTime = output.itemTime(forHostTime: CACurrentMediaTime())
        guard itemTime.isValid, output.hasNewPixelBuffer(forItemTime: itemTime),
              let pixelBuffer = output.copyPixelBuffer(forItemTime: itemTime, itemTimeForDisplay: nil) else {
            return
        }

        let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
        let extent = ciImage.extent
        guard let matrix = CIFilter(name: "CIColorMatrix"),
              let clamp = CIFilter(name: "CIColorClamp"),
              let premultiply = CIFilter(name: "CIPremultiply") else { return }

        // Matches the web SVG feColorMatrix filter to remove the black video background
        matrix.setValue(ciImage, forKey: kCIInputImageKey)
        matrix.setValue(CIVector(x: 1, y: 0, z: 0, w: 0), forKey: "inputRVector")
        matrix.setValue(CIVector(x: 0, y: 1, z: 0, w: 0), forKey: "inputGVector")
        matrix.setValue(CIVector(x: 0, y: 0, z: 1, w: 0), forKey: "inputBVector")
        matrix.setValue(CIVector(x: 3.2, y: 3.2, z: 3.2, w: 0), forKey: "inputAVector")
        matrix.setValue(CIVector(x: 0, y: 0, z: 0, w: -0.45), forKey: "inputBiasVector")

        clamp.setValue(matrix.outputImage, forKey: kCIInputImageKey)
        clamp.setValue(CIVector(x: 0, y: 0, z: 0, w: 0), forKey: "inputMinComponents")
        clamp.setValue(CIVector(x: 1, y: 1, z: 1, w: 1), forKey: "inputMaxComponents")

        premultiply.setValue(clamp.outputImage, forKey: kCIInputImageKey)

        if let outputImage = premultiply.outputImage,
           let cgImage = Self.ciContext.createCGImage(outputImage, from: extent) {
            eyeImageView.image = UIImage(cgImage: cgImage)
        }
    }
}

// MARK: - CoreAnimation Effects

private extension HeroSafetyEyeView {

    @objc func updateMotion() {
        stopMotion()
        guard window != nil,
              !UIAccessibility.isReduceMotionEnabled,
              UIApplication.shared.applicationState != .background else {
            eyeImageView.image = UIImage(named: "HeroSafetyEye")
            return
        }

        // Only create a display link when a video player was prepared.
        if let queuePlayer {
            queuePlayer.play()
            let link = CADisplayLink(target: self, selector: #selector(renderVideoFrame(_:)))
            link.preferredFrameRateRange = CAFrameRateRange(minimum: 15, maximum: 30, preferred: 24)
            link.add(to: .main, forMode: .common)
            displayLink = link
        }

        // 1. Conic radar sweep rotation (7s linear infinite)
        let rotation = CABasicAnimation(keyPath: "transform.rotation.z")
        rotation.fromValue = 0
        rotation.toValue = Double.pi * 2
        rotation.duration = 7.0
        rotation.repeatCount = .infinity
        sweepLayer.add(rotation, forKey: "protectionSweep")

        // 2. Radial aura pulse (4.2s ease-in-out infinite)
        let glowScale = CABasicAnimation(keyPath: "transform.scale")
        glowScale.fromValue = 0.90
        glowScale.toValue = 1.08
        let glowOpacity = CABasicAnimation(keyPath: "opacity")
        glowOpacity.fromValue = 0.55
        glowOpacity.toValue = 1.0
        let glowGroup = CAAnimationGroup()
        glowGroup.animations = [glowScale, glowOpacity]
        glowGroup.duration = 2.1
        glowGroup.autoreverses = true
        glowGroup.repeatCount = .infinity
        glowGroup.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        auraLayer.add(glowGroup, forKey: "protectionGlow")

        // 3. Expanding orbit rings (4.8s ease-out infinite)
        for (index, orbit) in orbitLayers.enumerated() {
            let scale = CABasicAnimation(keyPath: "transform.scale")
            scale.fromValue = 0.82
            scale.toValue = 1.14
            let opacity = CAKeyframeAnimation(keyPath: "opacity")
            opacity.values = [0.0, 0.75, 0.0]
            opacity.keyTimes = [0.0, 0.35, 1.0]
            let group = CAAnimationGroup()
            group.animations = [scale, opacity]
            group.duration = 4.8
            group.beginTime = CACurrentMediaTime() + Double(index) * 1.4
            group.repeatCount = .infinity
            group.timingFunction = CAMediaTimingFunction(name: .easeOut)
            orbit.add(group, forKey: "protectionOrbit")
        }

        // 4. Eye container floating motion (3.8s ease-in-out infinite)
        let floatAnim = CABasicAnimation(keyPath: "transform.translation.y")
        floatAnim.fromValue = 4
        floatAnim.toValue = -6
        floatAnim.duration = 1.9
        floatAnim.autoreverses = true
        floatAnim.repeatCount = .infinity
        floatAnim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        eyeContainer.layer.add(floatAnim, forKey: "protectionEyeFloat")

        // 5. Floating AI / URL / OCR tags
        for (index, tag) in tagViews.enumerated() {
            let tagFloat = CABasicAnimation(keyPath: "transform.translation.y")
            tagFloat.fromValue = 3
            tagFloat.toValue = -4
            tagFloat.duration = 1.6 + Double(index) * 0.25
            tagFloat.beginTime = CACurrentMediaTime() + Double(index) * 0.5
            tagFloat.autoreverses = true
            tagFloat.repeatCount = .infinity
            tagFloat.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            tag.layer.add(tagFloat, forKey: "protectionTagFloat")
        }
    }

    @objc func stopMotion() {
        displayLink?.invalidate()
        displayLink = nil
        queuePlayer?.pause()
        auraLayer.removeAllAnimations()
        sweepLayer.removeAllAnimations()
        orbitLayers.forEach { $0.removeAllAnimations() }
        eyeContainer.layer.removeAllAnimations()
        tagViews.forEach { $0.layer.removeAllAnimations() }
    }
}
