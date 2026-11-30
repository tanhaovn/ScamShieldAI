import UIKit

/// Follow-up explanation for the current result, matching the web API contract.
final class ExplanationAssistantViewController: UIViewController {
    private let result: ScanResult
    private let service = ScanService()
    private let scrollView = UIScrollView()
    private let messages = UIStackView()
    private let questionField = UITextField()
    private let sendButton = UIButton(type: .system)
    private var isLoading = false

    init(result: ScanResult) {
        self.result = result
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("ExplanationAssistantViewController chỉ được khởi tạo bằng code.")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        navigationItem.title = L10n.choose("Hỏi AI", "Ask AI")
        navigationItem.largeTitleDisplayMode = .never
        view.backgroundColor = AppTheme.pageBackgroundColor
        installAppBackground()

        scrollView.keyboardDismissMode = .interactive
        scrollView.translatesAutoresizingMaskIntoConstraints = false
        messages.axis = .vertical
        messages.spacing = 12
        messages.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(scrollView)
        scrollView.addSubview(messages)

        let composer = UIStackView()
        composer.axis = .vertical
        composer.spacing = 8
        composer.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(composer)
        let inputRow = UIStackView()
        inputRow.axis = .horizontal
        inputRow.spacing = 8
        composer.addArrangedSubview(inputRow)

        questionField.placeholder = L10n.choose("Hỏi thêm về kết quả này…", "Ask about this result…")
        questionField.accessibilityLabel = L10n.choose("Câu hỏi cho AI", "Question for AI")
        questionField.returnKeyType = .send
        questionField.delegate = self
        questionField.backgroundColor = AppTheme.fieldBackgroundColor
        questionField.textColor = AppTheme.titleColor
        questionField.layer.cornerRadius = 10
        questionField.layer.borderWidth = 1
        questionField.layer.borderColor = AppTheme.borderColor.cgColor
        questionField.leftView = UIView(frame: CGRect(x: 0, y: 0, width: 12, height: 1))
        questionField.leftViewMode = .always
        questionField.heightAnchor.constraint(greaterThanOrEqualToConstant: 48).isActive = true
        inputRow.addArrangedSubview(questionField)

        var sendConfiguration = UIButton.Configuration.filled()
        sendConfiguration.image = UIImage(systemName: "arrow.up")
        sendConfiguration.baseBackgroundColor = AppTheme.primaryColor
        sendConfiguration.baseForegroundColor = .white
        sendButton.configuration = sendConfiguration
        sendButton.accessibilityLabel = L10n.choose("Gửi câu hỏi", "Send question")
        sendButton.widthAnchor.constraint(greaterThanOrEqualToConstant: 48).isActive = true
        sendButton.addTarget(self, action: #selector(sendQuestion), for: .touchUpInside)
        inputRow.addArrangedSubview(sendButton)

        let notice = UILabel()
        notice.text = L10n.choose(
            "Khi bạn hỏi, kết quả và văn bản trích xuất được gửi đến máy chủ để AI giải thích. Câu trả lời có thể chưa chính xác.",
            "When you ask, the result and extracted text are sent to the server for an AI explanation. Answers may be inaccurate."
        )
        notice.font = .preferredFont(forTextStyle: .footnote)
        notice.adjustsFontForContentSizeCategory = true
        notice.textColor = AppTheme.secondaryTextColor
        notice.numberOfLines = 0
        composer.addArrangedSubview(notice)

        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: composer.topAnchor, constant: -8),
            messages.topAnchor.constraint(equalTo: scrollView.contentLayoutGuide.topAnchor, constant: 20),
            messages.leadingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.leadingAnchor, constant: 20),
            messages.trailingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.trailingAnchor, constant: -20),
            messages.widthAnchor.constraint(equalTo: scrollView.frameLayoutGuide.widthAnchor, constant: -40),
            messages.bottomAnchor.constraint(equalTo: scrollView.contentLayoutGuide.bottomAnchor, constant: -20),
            composer.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            composer.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            composer.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor, constant: -8)
        ])

        appendMessage(L10n.choose("Mình có thể giải thích các bằng chứng trong kết quả trên. Bạn muốn hỏi điều gì?",
                                  "I can explain the evidence in this result. What would you like to know?"), fromUser: false)
        let quickQuestion = UIButton(type: .system)
        var quickConfig = UIButton.Configuration.filled()
        quickConfig.title = L10n.choose("Tại sao nội dung này bị đánh dấu?", "Why was this content flagged?")
        quickConfig.baseBackgroundColor = AppTheme.softColor
        quickConfig.baseForegroundColor = AppTheme.primaryDarkColor
        quickConfig.cornerStyle = .capsule
        quickConfig.contentInsets = .init(top: 9, leading: 14, bottom: 9, trailing: 14)
        quickQuestion.configuration = quickConfig
        quickQuestion.contentHorizontalAlignment = .leading
        quickQuestion.titleLabel?.numberOfLines = 0
        quickQuestion.addAction(UIAction { [weak self] _ in
            self?.questionField.text = L10n.choose("Tại sao nội dung này bị đánh dấu?", "Why was this content flagged?")
            self?.sendQuestion()
        }, for: .touchUpInside)
        messages.addArrangedSubview(quickQuestion)
    }

    private func appendMessage(_ text: String, fromUser: Bool, isError: Bool = false) {
        let label = UILabel()
        label.text = text
        label.font = .preferredFont(forTextStyle: .body)
        label.adjustsFontForContentSizeCategory = true
        label.textColor = isError ? AppTheme.dangerousColor : (fromUser ? .white : AppTheme.titleColor)
        label.numberOfLines = 0
        let card = CardView()
        card.backgroundColor = isError
            ? AppTheme.dangerousSoftColor
            : (fromUser ? AppTheme.primaryDarkColor : AppTheme.cardBackgroundColor)
        if fromUser {
            card.layer.borderColor = AppTheme.primaryDarkColor.cgColor
        } else if isError {
            card.layer.borderColor = AppTheme.dangerousBorderColor.cgColor
        }
        card.addSubview(label)
        label.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            label.topAnchor.constraint(equalTo: card.topAnchor, constant: 13),
            label.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 15),
            label.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -15),
            label.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -13)
        ])
        messages.addArrangedSubview(card)
        view.layoutIfNeeded()
        scrollView.scrollRectToVisible(card.convert(card.bounds, to: scrollView), animated: true)
    }

    @objc private func sendQuestion() {
        let question = String((questionField.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines).prefix(600))
        guard question.count >= 2, !isLoading else { return }
        questionField.text = ""
        questionField.resignFirstResponder()
        appendMessage(question, fromUser: true)
        isLoading = true
        sendButton.isEnabled = false
        Task { [weak self] in
            guard let self else { return }
            do {
                let answer = try await service.explain(result: result, question: question)
                appendMessage(answer.answer, fromUser: false)
            } catch {
                appendMessage(error.localizedDescription, fromUser: false, isError: true)
            }
            isLoading = false
            sendButton.isEnabled = true
        }
    }
}

extension ExplanationAssistantViewController: UITextFieldDelegate {
    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        sendQuestion()
        return true
    }
}
