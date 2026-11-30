import UIKit

extension HistoryViewController: UISearchResultsUpdating {
    func updateSearchResults(for searchController: UISearchController) {
        guard currentState == .content || currentState == .empty else { return }
        refreshFilteredItems()
        tableView.reloadData()
        render(state: filteredItems.isEmpty ? .empty : .content)
    }
}

final class HistoryViewController: UIViewController {

    // MARK: - Dependencies

    private let historyService: HistoryService

    // MARK: - Properties

    private var items: [ScanHistoryItem] = []
    private var filteredItems: [ScanHistoryItem] = []
    private var localItemIDs = Set<Int>()
    private var currentState: State = .loading
    private var animatedItemIDs = Set<Int>()
    private var loadTask: Task<Void, Never>?
    private let pushAnimator = SlideInPushAnimator()
    private let searchController = UISearchController(searchResultsController: nil)
    private var clearLocalButton: UIBarButtonItem?

    // MARK: - UI Components

    private let tableView: UITableView = {
        let view = UITableView(frame: .zero, style: .plain)
        view.backgroundColor = .clear
        view.separatorStyle = .none
        // Allow filenames and accessibility text sizes to expand without clipping.
        view.rowHeight = UITableView.automaticDimension
        view.estimatedRowHeight = 148
        view.contentInset = UIEdgeInsets(top: 4, left: 0, bottom: 100, right: 0)
        view.refreshControl = UIRefreshControl()
        view.translatesAutoresizingMaskIntoConstraints = false
        return view
    }()

    private let summaryCard = GradientCardView(colors: AppTheme.heroGradientColors)
    private let filterControl = UISegmentedControl(items: [L10n.text("Tất cả"), L10n.choose("An toàn", "Safe"), L10n.text("Nghi ngờ"), L10n.text("Nguy hiểm")])
    fileprivate func refreshFilteredItems() {
        let levels: [RiskLevel] = [.safe, .suspicious, .dangerous]
        let index = filterControl.selectedSegmentIndex
        let query = (searchController.searchBar.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        filteredItems = items.filter { item in
            guard index <= 0 || item.riskLevel == levels[index - 1] else { return false }
            guard !query.isEmpty else { return true }
            let text = [item.originalFilename, String(item.id)].compactMap { $0 }.joined(separator: " ")
            return text.range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil
        }
    }
    private let countLabel = UILabel()
    private let statsLabel = UILabel()
    private let storageHintLabel = UILabel()

    private let stateStack = UIStackView()
    private let stateIcon = UIImageView()
    private let stateTitleLabel = UILabel()
    private let stateMessageLabel = UILabel()
    private let retryButton = UIButton(type: .system)
    private let activityIndicator = UIActivityIndicatorView(style: .large)

    // MARK: - Initialization

    init(historyService: HistoryService) {
        self.historyService = historyService
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("HistoryViewController chỉ được khởi tạo bằng code.")
    }

    deinit {
        loadTask?.cancel()
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        setupUI()
        configureActions()
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        if isViewLoaded { loadHistory(showLoadingState: items.isEmpty) }
    }
}

// MARK: - Setup UI

private extension HistoryViewController {

    func setupUI() {
        navigationItem.title = L10n.text("Lịch sử kiểm tra")
        navigationItem.largeTitleDisplayMode = .never
        view.backgroundColor = AppTheme.pageBackgroundColor
        navigationItem.backButtonDisplayMode = .minimal
        searchController.searchResultsUpdater = self
        searchController.obscuresBackgroundDuringPresentation = false
        searchController.searchBar.placeholder = L10n.choose("Tìm theo tên hoặc mã", "Search by name or ID")
        searchController.searchBar.tintColor = AppTheme.primaryColor
        navigationItem.searchController = searchController
        navigationItem.hidesSearchBarWhenScrolling = false
        let clearButton = UIBarButtonItem(image: UIImage(systemName: "trash"), style: .plain,
                                          target: self, action: #selector(confirmClearLocalHistory))
        clearButton.accessibilityLabel = L10n.choose("Xóa lịch sử trên iPhone", "Delete iPhone history")
        clearButton.isEnabled = false
        navigationItem.rightBarButtonItem = clearButton
        clearLocalButton = clearButton
        definesPresentationContext = true
        tableView.keyboardDismissMode = .onDrag

        tableView.registerCell(ScanHistoryCell.self)
        tableView.dataSource = self
        tableView.delegate = self

        configureSummaryCard()

        stateIcon.contentMode = .scaleAspectFit
        stateIcon.tintColor = AppTheme.primaryColor
        stateIcon.translatesAutoresizingMaskIntoConstraints = false

        stateTitleLabel.font = AppTheme.font(size: 20, weight: .bold)
        stateTitleLabel.adjustsFontForContentSizeCategory = true
        stateTitleLabel.numberOfLines = 0
        stateTitleLabel.textColor = AppTheme.titleColor
        stateTitleLabel.textAlignment = .center

        stateMessageLabel.font = AppTheme.font(size: 14)
        stateMessageLabel.adjustsFontForContentSizeCategory = true
        stateMessageLabel.textColor = AppTheme.secondaryTextColor
        stateMessageLabel.textAlignment = .center
        stateMessageLabel.numberOfLines = 0

        var retryConfiguration = UIButton.Configuration.tinted()
        retryConfiguration.title = L10n.text("Thử lại")
        retryConfiguration.image = UIImage(systemName: "arrow.clockwise")
        retryConfiguration.imagePadding = 7
        retryConfiguration.baseForegroundColor = AppTheme.primaryColor
        retryButton.configuration = retryConfiguration
        retryButton.enableSoftPressAnimation()

        stateStack.axis = .vertical
        stateStack.alignment = .center
        stateStack.spacing = 10
        [stateIcon, activityIndicator, stateTitleLabel, stateMessageLabel, retryButton]
            .forEach(stateStack.addArrangedSubview)
        stateStack.translatesAutoresizingMaskIntoConstraints = false

        installAppBackground()
        filterControl.selectedSegmentIndex = 0
        filterControl.selectedSegmentTintColor = AppTheme.cardBackgroundColor
        filterControl.backgroundColor = AppTheme.softColor
        filterControl.setTitleTextAttributes([.foregroundColor: AppTheme.titleColor, .font: UIFont.systemFont(ofSize: 11, weight: .semibold)], for: .normal)
        filterControl.translatesAutoresizingMaskIntoConstraints = false
        filterControl.addTarget(self, action: #selector(didChangeFilter), for: .valueChanged)
        view.addSubviews(summaryCard, filterControl, tableView, stateStack)
        NSLayoutConstraint.activate([
            summaryCard.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
            summaryCard.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 20),
            summaryCard.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -20),

            filterControl.topAnchor.constraint(equalTo: summaryCard.bottomAnchor, constant: 18),
            filterControl.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 20),
            filterControl.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -20),
            filterControl.heightAnchor.constraint(equalToConstant: 44),
            tableView.topAnchor.constraint(equalTo: filterControl.bottomAnchor, constant: 12),
            tableView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            tableView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            tableView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            stateStack.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            stateStack.centerYAnchor.constraint(equalTo: tableView.centerYAnchor, constant: -30),
            stateStack.leadingAnchor.constraint(greaterThanOrEqualTo: view.leadingAnchor, constant: 36),
            stateStack.trailingAnchor.constraint(lessThanOrEqualTo: view.trailingAnchor, constant: -36),
            stateIcon.widthAnchor.constraint(equalToConstant: 58),
            stateIcon.heightAnchor.constraint(equalToConstant: 58)
        ])
    }

    func configureSummaryCard() {
        summaryCard.translatesAutoresizingMaskIntoConstraints = false
        let radar = UIImageView(image: UIImage(systemName: "clock.arrow.circlepath"))
        radar.preferredSymbolConfiguration = .init(pointSize: 28, weight: .semibold)
        radar.tintColor = AppTheme.mintColor
        radar.contentMode = .center
        radar.backgroundColor = UIColor.white.withAlphaComponent(0.10)
        radar.layer.cornerRadius = 16
        radar.layer.borderWidth = 1
        radar.layer.borderColor = AppTheme.mintColor.withAlphaComponent(0.3).cgColor
        radar.translatesAutoresizingMaskIntoConstraints = false
        radar.startGentleFloatAnimation(amplitude: 3, duration: 2.0)

        let liveDot = UIView()
        liveDot.backgroundColor = UIColor(red: 0.21, green: 0.83, blue: 0.50, alpha: 1)
        liveDot.layer.cornerRadius = 3.5
        liveDot.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            liveDot.widthAnchor.constraint(equalToConstant: 7),
            liveDot.heightAnchor.constraint(equalToConstant: 7)
        ])
        liveDot.startPulseDotAnimation()

        let eyebrow = UILabel()
        eyebrow.text = L10n.choose("LỊCH SỬ KIỂM TRA", "CHECK HISTORY")
        eyebrow.font = .systemFont(ofSize: 10, weight: .bold)
        eyebrow.textColor = AppTheme.kickerColor
        let eyebrowRow = UIStackView(arrangedSubviews: [liveDot, eyebrow, UIView()])
        eyebrowRow.alignment = .center
        eyebrowRow.spacing = 6

        countLabel.text = L10n.choose("Các nội dung bạn đã kiểm tra", "Content you have checked")
        countLabel.font = AppTheme.displayFont(size: 22, weight: .bold)
        countLabel.adjustsFontForContentSizeCategory = true
        countLabel.textColor = .white
        countLabel.numberOfLines = 0
        storageHintLabel.text = L10n.choose("Lịch sử lưu trên thiết bị.", "History saved on this device.")
        storageHintLabel.font = .systemFont(ofSize: 12)
        storageHintLabel.textColor = .white.withAlphaComponent(0.78)
        storageHintLabel.numberOfLines = 0
        statsLabel.font = .monospacedDigitSystemFont(ofSize: 13, weight: .semibold)
        statsLabel.adjustsFontForContentSizeCategory = true
        statsLabel.textColor = AppTheme.mintColor
        statsLabel.numberOfLines = 0
        let text = UIStackView(arrangedSubviews: [eyebrowRow, countLabel, statsLabel, storageHintLabel])
        text.axis = .vertical
        text.spacing = 6
        let stack = UIStackView(arrangedSubviews: [text, radar])
        stack.alignment = .center
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false
        summaryCard.addSubview(stack)
        NSLayoutConstraint.activate([
            radar.widthAnchor.constraint(equalToConstant: 52),
            radar.heightAnchor.constraint(equalToConstant: 52),
            stack.topAnchor.constraint(equalTo: summaryCard.topAnchor, constant: 18),
            stack.leadingAnchor.constraint(equalTo: summaryCard.leadingAnchor, constant: 20),
            stack.trailingAnchor.constraint(equalTo: summaryCard.trailingAnchor, constant: -16),
            stack.bottomAnchor.constraint(equalTo: summaryCard.bottomAnchor, constant: -20)
        ])
    }

    func configureActions() {
        NotificationCenter.default.addObserver(self, selector: #selector(didCompleteScan), name: AccountSession.didChange, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(didCompleteScan), name: .historyDidChange, object: nil)
        tableView.refreshControl?.addTarget(self, action: #selector(didPullToRefresh), for: .valueChanged)
        retryButton.addTarget(self, action: #selector(didTapRetry), for: .touchUpInside)
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(didCompleteScan),
            name: .scanDidComplete,
            object: nil
        )
    }
}

// MARK: - Data

private extension HistoryViewController {

    enum State {
        case loading
        case content
        case empty
        case error
    }

    func loadHistory(showLoadingState: Bool) {
        loadTask?.cancel()
        if showLoadingState { render(state: .loading) }

        loadTask = Task { [weak self] in
            guard let self else { return }

            do {
                var local = try await historyService.fetchHistory()
                var loadedItems = local
                var hint = L10n.choose("Lịch sử khách lưu trên thiết bị.", "Guest history stays on this device.")
                if AccountSession.shared.token != nil {
                    do {
                        if !AccountSession.shared.isAuthenticated { try await AccountSession.shared.restore() }
                        let account = try await historyService.fetchAccountHistory()
                        loadedItems = HistoryService.merge(local: local, account: account)
                        hint = L10n.choose("Đã tải lịch sử tài khoản từ máy chủ.", "Account history loaded from the server.")
                    } catch {
                        if AccountSession.shared.token == nil {
                            local = try await historyService.fetchHistory()
                            loadedItems = local
                        }
                        hint = L10n.choose("Chưa đồng bộ được với máy chủ. Kéo xuống để thử lại.",
                                           "Could not sync with the server. Pull to retry.")
                    }
                }
                guard !Task.isCancelled else { return }
                items = loadedItems
                refreshFilteredItems()
                localItemIDs = Set(local.map(\.id))
                clearLocalButton?.isEnabled = !localItemIDs.isEmpty
                storageHintLabel.text = hint
                tableView.refreshControl?.endRefreshing()
                tableView.reloadData()
                updateHistoryControls()
                render(state: filteredItems.isEmpty ? .empty : .content)
            } catch {
                guard !Task.isCancelled else { return }
                tableView.refreshControl?.endRefreshing()
                render(state: .error)
            }
        }
    }

    func render(state: State) {
        currentState = state
        tableView.isHidden = state != .content
        summaryCard.isHidden = false
        stateStack.isHidden = state == .content
        activityIndicator.stopAnimating()
        stateIcon.isHidden = false
        stateTitleLabel.isHidden = false
        retryButton.isHidden = true

        switch state {
        case .loading:
            stateIcon.isHidden = true
            stateTitleLabel.isHidden = true
            stateMessageLabel.text = L10n.text("Đang tải lịch sử...")
            activityIndicator.startAnimating()
        case .content:
            break
        case .empty:
            stateIcon.image = UIImage(systemName: "clock.badge.questionmark")
            stateTitleLabel.text = items.isEmpty ? L10n.text("Chưa có lịch sử") : L10n.text("Chưa có kết quả phù hợp")
            stateMessageLabel.text = items.isEmpty ? L10n.choose("Các lượt kiểm tra sẽ xuất hiện tại đây.", "Your checks will appear here.") : L10n.text("Thử đổi từ khóa hoặc chọn một mức rủi ro khác.")
        case .error:
            stateIcon.image = UIImage(systemName: "wifi.exclamationmark")
            stateTitleLabel.text = L10n.text("Không thể tải dữ liệu")
            stateMessageLabel.text = L10n.text("Chưa đọc được lịch sử trên thiết bị. Vui lòng thử lại.")
            retryButton.isHidden = false
        }
    }

    func updateHistoryControls() {
        countLabel.text = L10n.choose("Các nội dung bạn đã kiểm tra", "Content you have checked")
        let average = items.isEmpty ? 0 : Int((Double(items.reduce(0) { $0 + $1.riskScore }) / Double(items.count)).rounded())
        let dangerCount = items.filter { $0.riskLevel == .dangerous }.count
        statsLabel.text = L10n.choose("\(items.count) lượt quét · Điểm TB \(average)/100 · \(dangerCount) cảnh báo cao",
                                      "\(items.count) checks · Avg \(average)/100 · \(dangerCount) high warnings")
        statsLabel.isHidden = false
        tableView.isUserInteractionEnabled = true
    }
}

// MARK: - Actions

private extension HistoryViewController {

    @objc func didChangeFilter() {
        guard currentState == .content || currentState == .empty else { return }
        animatedItemIDs.removeAll()
        refreshFilteredItems()
        tableView.reloadData()
        render(state: filteredItems.isEmpty ? .empty : .content)
        UISelectionFeedbackGenerator().selectionChanged()
    }

    @objc func didPullToRefresh() {
        loadHistory(showLoadingState: false)
    }

    @objc func didTapRetry() {
        loadHistory(showLoadingState: true)
    }

    @objc func didCompleteScan() {
        loadHistory(showLoadingState: items.isEmpty)
    }

    @objc func confirmClearLocalHistory() {
        guard !localItemIDs.isEmpty, presentedViewController == nil else { return }
        let alert = UIAlertController(
            title: L10n.choose("Xóa lịch sử trên iPhone?", "Delete iPhone history?"),
            message: L10n.choose("Ảnh và kết quả lưu trên iPhone này sẽ bị xóa vĩnh viễn. Lịch sử tài khoản trên máy chủ không bị ảnh hưởng.",
                                 "Photos and results stored on this iPhone will be permanently deleted. Account history on the server is unaffected."),
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: L10n.choose("Hủy", "Cancel"), style: .cancel))
        alert.addAction(UIAlertAction(title: L10n.choose("Xóa trên iPhone", "Delete on iPhone"), style: .destructive) { [weak self] _ in
            guard let self else { return }
            Task {
                do {
                    _ = try await self.historyService.clearHistory()
                    NotificationCenter.default.post(name: .historyDidChange, object: nil)
                } catch { self.showErrorAlert(message: error.localizedDescription) }
            }
        })
        present(alert, animated: true)
    }

    func confirmDeleteLocalItem(_ item: ScanHistoryItem) {
        guard localItemIDs.contains(item.id), presentedViewController == nil else { return }
        let alert = UIAlertController(
            title: L10n.choose("Xóa lượt kiểm tra?", "Delete this check?"),
            message: L10n.choose("Ảnh và kết quả lưu trên iPhone này sẽ bị xóa vĩnh viễn.",
                                 "The photo and result stored on this iPhone will be permanently deleted."),
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: L10n.choose("Hủy", "Cancel"), style: .cancel))
        alert.addAction(UIAlertAction(title: L10n.choose("Xóa", "Delete"), style: .destructive) { [weak self] _ in
            guard let self else { return }
            Task {
                do {
                    try await self.historyService.deleteHistoryItem(id: item.id)
                    NotificationCenter.default.post(name: .historyDidChange, object: nil)
                } catch { self.showErrorAlert(message: error.localizedDescription) }
            }
        })
        present(alert, animated: true)
    }


}

// MARK: - Table Data Source

extension HistoryViewController: UITableViewDataSource {

    func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int {
        filteredItems.count
    }

    func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let cell: ScanHistoryCell = tableView.dequeueCell(for: indexPath)
        cell.configure(item: filteredItems[indexPath.row])
        return cell
    }
}

// MARK: - Table Delegate

extension HistoryViewController: UITableViewDelegate {

    func tableView(_ tableView: UITableView, trailingSwipeActionsConfigurationForRowAt indexPath: IndexPath) -> UISwipeActionsConfiguration? {
        guard filteredItems.indices.contains(indexPath.row) else { return nil }
        let item = filteredItems[indexPath.row]
        guard localItemIDs.contains(item.id) else { return nil }
        let action = UIContextualAction(style: .destructive, title: L10n.choose("Xóa", "Delete")) { [weak self] _, _, completion in
            completion(false)
            self?.confirmDeleteLocalItem(item)
        }
        action.image = UIImage(systemName: "trash")
        return UISwipeActionsConfiguration(actions: [action])
    }

    func tableView(
        _ tableView: UITableView,
        willDisplay cell: UITableViewCell,
        forRowAt indexPath: IndexPath
    ) {
        guard filteredItems.indices.contains(indexPath.row) else { return }
        let itemID = filteredItems[indexPath.row].id

        // Mỗi kết quả chỉ trượt vào một lần để cuộn danh sách vẫn nhẹ và tự nhiên.
        guard animatedItemIDs.insert(itemID).inserted,
              !UIAccessibility.isReduceMotionEnabled else {
            cell.alpha = 1
            cell.transform = .identity
            return
        }

        cell.alpha = 0.78
        cell.transform = CGAffineTransform(translationX: 0, y: 6)
        UIView.animate(
            withDuration: 0.28,
            delay: min(Double(indexPath.row) * 0.025, 0.10),
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            cell.alpha = 1
            cell.transform = .identity
        }
    }

    func tableView(_ tableView: UITableView, didSelectRowAt indexPath: IndexPath) {
        // Gán delegate trước khi push để dùng hiệu ứng spring tuỳ chỉnh.
        navigationController?.delegate = self
        let item = filteredItems[indexPath.row]
        navigationController?.pushViewController(HistoryDetailViewController(item: item), animated: true)
    }


}

// MARK: - Navigation Transition Delegate

extension HistoryViewController: UINavigationControllerDelegate {

    func navigationController(
        _ navigationController: UINavigationController,
        animationControllerFor operation: UINavigationController.Operation,
        from fromVC: UIViewController,
        to toVC: UIViewController
    ) -> (any UIViewControllerAnimatedTransitioning)? {
        // Chỉ dùng animator tuỳ chỉnh khi push vào màn chi tiết.
        // Pop (vuốt back) dùng animation mặc định của UIKit (trả về nil).
        if operation == .push, toVC is HistoryDetailViewController {
            return pushAnimator
        }
        return nil
    }

    func navigationController(
        _ navigationController: UINavigationController,
        didShow viewController: UIViewController,
        animated: Bool
    ) {
        // Sau khi transition hoàn tất, trả delegate về nil để không ảnh hưởng
        // đến gesture vuốt back hoặc các màn hình khác trong navigation stack.
        if viewController is HistoryDetailViewController {
            navigationController.delegate = nil
        }
    }
}
