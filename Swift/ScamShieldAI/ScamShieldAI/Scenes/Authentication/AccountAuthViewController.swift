import UIKit

/// Sign in or register a standard account using the same API as the web app.
final class AccountAuthViewController: UIViewController, UITextFieldDelegate {
    private let scrollView = UIScrollView()
    private let modeControl = UISegmentedControl(items: [L10n.choose("Đăng nhập", "Sign in"), L10n.choose("Đăng ký", "Register")])
    private let nameField = UITextField()
    private var nameRow: UIStackView?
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

        scrollView.keyboardDismissMode = .interactive
        scrollView.translatesAutoresizingMaskIntoConstraints = false
        NotificationCenter.default.addObserver(self, selector: #selector(revealFocusedField),
                                               name: UIResponder.keyboardDidShowNotification, object: nil)
        view.addSubview(scrollView)

        let stack = UIStackView()
        stack.axis = .vertical
        stack.spacing = 16
        stack.translatesAutoresizingMaskIntoConstraints = false
        scrollView.addSubview(stack)

        let hero = GradientCardView(colors: AppTheme.heroGradientColors)
        let heroKicker = UILabel()
        heroKicker.text = "PERSONAL SAFETY ACCOUNT"
        heroKicker.font = AppTheme.font(size: 10, weight: .bold)
        heroKicker.textColor = AppTheme.kickerColor
        let heading = UILabel()
        heading.text = L10n.choose("Lưu lịch sử kiểm tra theo tài khoản", "Keep your checks with you")
        heading.font = AppTheme.displayFont(size: 23, weight: .bold)
        heading.adjustsFontForContentSizeCategory = true
        heading.textColor = .white
        heading.numberOfLines = 0

        let detail = UILabel()
        detail.text = L10n.choose("Đăng nhập để lưu và xem lại lịch sử kiểm tra. Bạn vẫn có thể tiếp tục với tài khoản khách.",
                                  "Sign in to access your check history. You can still continue as a guest.")
        detail.font = AppTheme.font(size: 13)
        detail.adjustsFontForContentSizeCategory = true
        detail.textColor = UIColor.white.withAlphaComponent(0.84)
        detail.numberOfLines = 0
        let heroStack = UIStackView(arrangedSubviews: [heroKicker, heading, detail])
        heroStack.axis = .vertical
        heroStack.spacing = 6
        heroStack.translatesAutoresizingMaskIntoConstraints = false
        hero.addSubview(heroStack)
        NSLayoutConstraint.activate([
            heroStack.topAnchor.constraint(equalTo: hero.topAnchor, constant: 20),
            heroStack.leadingAnchor.constraint(equalTo: hero.leadingAnchor, constant: 20),
            heroStack.trailingAnchor.constraint(equalTo: hero.trailingAnchor, constant: -20),
            heroStack.bottomAnchor.constraint(equalTo: hero.bottomAnchor, constant: -22)
        ])

        let form = UIStackView()
        form.axis = .vertical
        form.spacing = 14
        form.translatesAutoresizingMaskIntoConstraints = false
        let card = CardView()
        card.addSubview(form)

        modeControl.selectedSegmentIndex = 0
        modeControl.accessibilityIdentifier = "account.auth.mode"
        modeControl.addTarget(self, action: #selector(changeMode), for: .valueChanged)
        let fullNameRow = fieldRow(L10n.choose("Tên hiển thị", "Display name"), field: nameField,
                                   placeholder: L10n.choose("Tên của bạn", "Your name"), contentType: .name)
        nameField.autocapitalizationType = .words
        nameField.returnKeyType = .next
        nameField.delegate = self
        nameField.accessibilityIdentifier = "account.register.name"
        nameRow = fullNameRow
        fullNameRow.isHidden = true

        let emailRow = fieldRow(L10n.choose("Email", "Email"), field: emailField,
                                placeholder: "you@example.com", contentType: .username)
        emailField.keyboardType = .emailAddress
        emailField.autocapitalizationType = .none
        emailField.autocorrectionType = .no
        emailField.returnKeyType = .next
        emailField.delegate = self
        let passwordRow = fieldRow(L10n.choose("Mật khẩu", "Password"), field: passwordField,
                                   placeholder: L10n.choose("Nhập mật khẩu", "Enter password"), contentType: .password)
        passwordField.isSecureTextEntry = true
        passwordField.returnKeyType = .go
        passwordField.delegate = self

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

        [modeControl, fullNameRow, emailRow, passwordRow, errorLabel, submitButton].forEach(form.addArrangedSubview)
        [hero, card].forEach(stack.addArrangedSubview)
        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor),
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

    @objc private func revealFocusedField() {
        guard let field = [nameField, emailField, passwordField].first(where: \.isFirstResponder) else { return }
        view.layoutIfNeeded()
        scrollView.scrollRectToVisible(field.convert(field.bounds, to: scrollView).insetBy(dx: 0, dy: -16), animated: true)
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        if textField === nameField { emailField.becomeFirstResponder() }
        else if textField === emailField { passwordField.becomeFirstResponder() }
        else { submit() }
        return true
    }

    @objc private func changeMode() {
        nameRow?.isHidden = modeControl.selectedSegmentIndex == 0
        passwordField.textContentType = modeControl.selectedSegmentIndex == 0 ? .password : .newPassword
        submitButton.setTitle(modeControl.selectedSegmentIndex == 0
            ? L10n.choose("Đăng nhập", "Sign in") : L10n.choose("Tạo tài khoản", "Create account"), for: .normal)
        errorLabel.isHidden = true
        view.endEditing(true)
    }

    @objc private func submit() {
        let account = emailField.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let password = passwordField.text ?? ""
        let registering = modeControl.selectedSegmentIndex == 1
        let fullName = nameField.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard account.contains("@"), !account.hasPrefix("@"), !account.hasSuffix("@"),
              (registering ? password.count >= 8 && password.count <= 128 && fullName.count >= 2 : !password.isEmpty) else {
            errorLabel.text = registering
                ? L10n.choose("Nhập tên ít nhất 2 ký tự, email và mật khẩu từ 8 ký tự.", "Enter a name of at least 2 characters, an email and a password of at least 8 characters.")
                : L10n.choose("Nhập email và mật khẩu hợp lệ.", "Enter a valid email and password.")
            errorLabel.isHidden = false
            return
        }
        submitButton.isEnabled = false
        errorLabel.isHidden = true
        view.endEditing(true)
        Task { [weak self] in
            guard let self else { return }
            do {
                if registering {
                    try await AccountSession.shared.register(account: account, password: password, fullName: fullName)
                } else {
                    try await AccountSession.shared.signIn(account: account, password: password)
                }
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
