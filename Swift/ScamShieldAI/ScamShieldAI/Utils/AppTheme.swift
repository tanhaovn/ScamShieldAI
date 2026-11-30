import UIKit

enum AppTheme {

    // MARK: - Colors

    // Synchronized with the web public/admin theme tokens (styles.css, theme.css, ScanPage.css, account-pages.css).
    static let primaryColor = adaptive(0x1BAA69, 0x36CC7F)
    static let primaryDarkColor = adaptive(0x138751, 0x8FFFC9)
    static let accentColor = primaryColor
    static let linkColor = adaptive(0x2D78B5, 0x8EBEE9)
    static let violetColor = adaptive(0x7862A5, 0xBEABEB)

    static func displayFont(size: CGFloat, weight: UIFont.Weight) -> UIFont {
        let base = UIFont.systemFont(ofSize: size, weight: weight)
        return UIFontMetrics(forTextStyle: .headline).scaledFont(for: base)
    }

    static func font(size: CGFloat, weight: UIFont.Weight = .regular, style: UIFont.TextStyle = .body) -> UIFont {
        UIFontMetrics(forTextStyle: style).scaledFont(for: .systemFont(ofSize: size, weight: weight))
    }

    // Web hero gradient: linear-gradient(118deg, #08353c, #0b4c44 62%, #17664f) / #10373e
    static let brandDark = color(0x10373E)
    static let brandMid = color(0x0B4C44)
    static let brandDeep = color(0x08353C)
    static let brandEmerald = color(0x17664F)
    static let heroGradientColors: [UIColor] = [brandDeep, brandMid, brandEmerald]

    static let mintColor = color(0x8FFFC9)
    static let kickerColor = color(0x81C9AA)
    static let softColor = adaptive(0xDCFAEA, 0x173D31)
    static let surfaceMutedColor = adaptive(0xF6FAF8, 0x16332B)
    static let titleColor = adaptive(0x16362D, 0xEDF7F3)
    static let secondaryTextColor = adaptive(0x526B61, 0xADC6BB)
    static let pageBackgroundColor = adaptive(0xF5F8F6, 0x091B17)
    static let fieldBackgroundColor = adaptive(0xF7FAF9, 0x16332B)
    static let cardBackgroundColor = adaptive(0xFFFFFF, 0x102822)
    static let borderColor = adaptive(0xDCE9E3, 0x31574A)

    // Risk level foreground, soft background, and border colors matching web badges & verdict cards
    static let safeColor = adaptive(0x198555, 0x36CC7F)
    static let suspiciousColor = adaptive(0x866313, 0xF5D28C)
    static let dangerousColor = adaptive(0xAA3930, 0xFFB5AB)

    static let safeSoftColor = adaptive(0xEDF4EF, 0x173D31)
    static let suspiciousSoftColor = adaptive(0xFFF9E9, 0x393321)
    static let dangerousSoftColor = adaptive(0xFFF3EF, 0x3C2727)

    static let safeBorderColor = adaptive(0x24A26B, 0x36CC7F)
    static let suspiciousBorderColor = adaptive(0xBF8C26, 0x8B7643)
    static let dangerousBorderColor = adaptive(0xCB5346, 0x97554D)

    static let highlightMarkBackgroundColor = adaptive(0xFFF3D8, 0x554420)
    static let highlightMarkTextColor = adaptive(0x875B08, 0xFFE4AD)

    private static func adaptive(_ light: UInt32, _ dark: UInt32) -> UIColor {
        let lightColor = color(light), darkColor = color(dark)
        return UIColor { $0.userInterfaceStyle == .dark ? darkColor : lightColor }
    }

    private static func color(_ hex: UInt32) -> UIColor {
        UIColor(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: 1
        )
    }

    // MARK: - Risk Presentation

    static func color(for riskLevel: RiskLevel) -> UIColor {
        switch riskLevel {
        case .safe:
            return safeColor
        case .suspicious:
            return suspiciousColor
        case .dangerous:
            return dangerousColor
        }
    }

    static func softBackgroundColor(for riskLevel: RiskLevel) -> UIColor {
        switch riskLevel {
        case .safe:
            return safeSoftColor
        case .suspicious:
            return suspiciousSoftColor
        case .dangerous:
            return dangerousSoftColor
        }
    }

    static func borderColor(for riskLevel: RiskLevel) -> UIColor {
        switch riskLevel {
        case .safe:
            return safeBorderColor
        case .suspicious:
            return suspiciousBorderColor
        case .dangerous:
            return dangerousBorderColor
        }
    }
}
