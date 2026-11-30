import UIKit

/// Sign in to an existing standard account using the same API as the web app.
final class AccountAuthViewController: UIViewController {
    private let emailField = UITextField()
    private let passwordField = UITextField()
    private let errorLabel = UILabel()
    private let submitButton = UIButton(type: .system)

    override func viewDidLoad() {
        super.viewDidLoad()
        navigationItem.title = L10n.choose("Tài khoản", "Account")
        navigationItem.largeTitleDisplayMode = .never
        view.backgroundColor = AppTheme.pageBackgroundColor
        installAppBackground()

        let scrollView = UIScrollView()
        scrollView.keyboardDismissMode = .interactive
        scrollView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(scrollView)

        let stack = UIStackView()
        stack.axis = .vertical
        stack.spacing = 16
        stack.translatesAutoresizingMaskIntoConstraints = false
        scrollView.addSubview(stack)

        let heading = UILabel()
        heading.text = L10n.choose("Đồng bộ lịch sử kiểm tra", "Sync your check history")
        heading.font = .preferredFont(forTextStyle: .title2)
        heading.adjustsFontForContentSizeCategory = true
        heading.textColor = AppTheme.titleColor
        heading.numberOfLines = 0

        let detail = UILabel()
        detail.text = L10n.choose("Đăng nhập để xem các lượt kiểm tra của cùng tài khoản trên thiết bị khác. Bạn vẫn có thể quét mà không cần tài khoản.",
                                  "Sign in to see this account's checks across devices. You can still scan without an account.")
        detail.font = .preferredFont(forTextStyle: .subheadline)
        detail.adjustsFontForContentSizeCategory = true
        detail.textColor = AppTheme.secondaryTextColor
        detail.numberOfLines = 0

        let form = UIStackView()
        form.axis = .vertical
        form.spacing = 14
        form.translatesAutoresizingMaskIntoConstraints = false
        let card = CardView()
        card.addSubview(form)

        let emailRow = fieldRow(L10n.choose("Email", "Email"), field: emailField,
                                placeholder: "you@example.com", contentType: .username)
        emailField.keyboardType = .emailAddress
        emailField.autocapitalizationType = .none
        emailField.autocorrectionType = .no
        let passwordRow = fieldRow(L10n.choose("Mật khẩu", "Password"), field: passwordField,
                                   placeholder: L10n.choose("Nhập mật khẩu", "Enter password"), contentType: .password)
        passwordField.isSecureTextEntry = true

        errorLabel.textColor = AppTheme.dangerousColor
        errorLabel.font = .preferredFont(forTextStyle: .footnote)
        errorLabel.adjustsFontForContentSizeCategory = true
        errorLabel.numberOfLines = 0
        errorLabel.isHidden = true

        submitButton.backgroundColor = AppTheme.primaryColor
        submitButton.setTitleColor(.white, for: .normal)
        submitButton.titleLabel?.font = .preferredFont(forTextStyle: .headline)
        submitButton.layer.cornerRadius = 12
        submitButton.heightAnchor.constraint(greaterThanOrEqualToConstant: 50).isActive = true
        submitButton.setTitle(L10n.choose("Đăng nhập", "Sign in"), for: .normal)
        submitButton.addTarget(self, action: #selector(submit), for: .touchUpInside)

        [emailRow, passwordRow, errorLabel, submitButton].forEach(form.addArrangedSubview)
        [heading, detail, card].forEach(stack.addArrangedSubview)
        stack.setCustomSpacing(4, after: heading)
        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            stack.topAnchor.constraint(equalTo: scrollView.contentLayoutGuide.topAnchor, constant: 24),
            stack.leadingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.leadingAnchor, constant: 20),
            stack.trailingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.trailingAnchor, constant: -20),
            stack.widthAnchor.constraint(equalTo: scrollView.frameLayoutGuide.widthAnchor, constant: -40),
            stack.bottomAnchor.constraint(equalTo: scrollView.contentLayoutGuide.bottomAnchor, constant: -32),
            form.topAnchor.constraint(equalTo: card.topAnchor, constant: 20),
            form.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 20),
            form.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -20),
            form.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -20)
        ])
    }

    private func makeLabel(_ text: String) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = .preferredFont(forTextStyle: .subheadline)
        label.adjustsFontForContentSizeCategory = true
        label.textColor = AppTheme.titleColor
        return label
    }

    private func configure(_ field: UITextField, placeholder: String, contentType: UITextContentType) {
        field.placeholder = placeholder
        field.textContentType = contentType
        field.backgroundColor = AppTheme.fieldBackgroundColor
        field.textColor = AppTheme.titleColor
        field.layer.cornerRadius = 10
        field.layer.borderWidth = 1
        field.layer.borderColor = AppTheme.borderColor.cgColor
        field.leftView = UIView(frame: CGRect(x: 0, y: 0, width: 12, height: 1))
        field.leftViewMode = .always
        field.heightAnchor.constraint(greaterThanOrEqualToConstant: 48).isActive = true
    }

    private func fieldRow(_ title: String, field: UITextField, placeholder: String,
                          contentType: UITextContentType) -> UIStackView {
        configure(field, placeholder: placeholder, contentType: contentType)
        let row = UIStackView(arrangedSubviews: [makeLabel(title), field])
        row.axis = .vertical
        row.spacing = 6
        return row
    }

    @objc private func submit() {
        let account = emailField.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let password = passwordField.text ?? ""
        guard account.contains("@"), !account.hasPrefix("@"), !account.hasSuffix("@"),
              !password.isEmpty else {
            errorLabel.text = L10n.choose("Nhập email và mật khẩu hợp lệ.", "Enter a valid email and password.")
            errorLabel.isHidden = false
            return
        }
        submitButton.isEnabled = false
        errorLabel.isHidden = true
        view.endEditing(true)
        Task { [weak self] in
            guard let self else { return }
            do {
                try await AccountSession.shared.signIn(account: account, password: password)
                passwordField.text = nil
                navigationController?.popViewController(animated: true)
            } catch {
                errorLabel.text = error.localizedDescription
                errorLabel.isHidden = false
            }
            submitButton.isEnabled = true
        }
    }
}
