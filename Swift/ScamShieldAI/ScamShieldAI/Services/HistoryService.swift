import Foundation

/// Local scan history. Signed-in history is fetched separately and merged for display.
final class HistoryService {

    // MARK: - Local Storage

    private static var directory: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("ScamShieldHistory", isDirectory: true)
    }

    static func localImageURL(filename: String) -> URL {
        directory.appendingPathComponent(filename)
    }

    private let storageDirectory: URL

    init(directory: URL? = nil) {
        storageDirectory = directory ?? Self.directory
    }

    private var recordsURL: URL { storageDirectory.appendingPathComponent("history.json") }
    // MARK: - History

    func fetchHistory() async throws -> [ScanHistoryItem] {
        let ownerID = await MainActor.run { AccountSession.shared.historyOwnerID }
        return Self.visibleRecords(try await readRecordsAsync(), ownerUserID: ownerID)
    }

    static func visibleRecords(_ records: [ScanHistoryItem], ownerUserID: Int?) -> [ScanHistoryItem] {
        if let ownerUserID { return records.filter { $0.ownerUserID == ownerUserID } }
        // Earlier local account scans have a server ID; keep them out of guest history.
        return records.filter { $0.ownerUserID == nil && $0.result?.scanID == nil }
    }

    func fetchAccountHistory() async throws -> [ScanHistoryItem] {
        let rows = try await AccountSession.shared.rows(path: "/scan-history")
        return rows.compactMap { row in
            if let data = try? JSONSerialization.data(withJSONObject: row),
               var item = try? JSONDecoder().decode(ScanHistoryItem.self, from: data) {
                item.result = Self.decodeAccountResult(row, id: item.id)
                return item
            }
            guard let id = (row["id"] as? NSNumber)?.intValue else { return nil }
            let score = (row["risk_score"] as? NSNumber)?.intValue ?? 0
            let level = RiskLevel(rawValue: row["risk_level"] as? String ?? "") ?? .suspicious
            var item = ScanHistoryItem(
                id: id, imageURL: row["image_url"] as? String,
                originalFilename: row["original_filename"] as? String,
                riskScore: score, riskLevel: level,
                scamCategoryID: (row["scam_category_id"] as? NSNumber)?.intValue,
                extractedText: row["extracted_text"] as? String,
                explanation: row["explanation"] as? String,
                suggestedAction: row["suggested_action"] as? String,
                highlightedRegions: nil, createdAt: row["created_at"] as? String,
                sourceType: row["source_type"] as? String)
            item.result = Self.decodeAccountResult(row, id: id)
            return item
        }
    }

    static func decodeAccountResult(_ row: [String: Any], id: Int) -> ScanResult? {
        var payload = row
        payload["scan_id"] = id
        payload["extracted_text"] = row["extracted_text"] as? String ?? ""
        payload["text_risk_score"] = row["text_risk_score"] as? Int ?? 0
        payload["visual_risk_score"] = row["visual_risk_score"] as? Int ?? 0
        payload["image_model_available"] = row["image_model_available"] as? Bool ?? false
        payload["image_model_score"] = row["image_model_score"] as? Int ?? 0
        payload["highlighted_terms"] = row["highlighted_terms"] as? [String] ?? []
        payload["visual_flags"] = row["visual_flags"] as? [String] ?? []
        payload["explanation"] = row["explanation"] as? String ?? ""
        payload["suggested_action"] = row["suggested_action"] as? String ?? ""
        guard JSONSerialization.isValidJSONObject(payload),
              let data = try? JSONSerialization.data(withJSONObject: payload) else { return nil }
        return try? JSONDecoder().decode(ScanResult.self, from: data)
    }

    static func merge(local: [ScanHistoryItem], account: [ScanHistoryItem]) -> [ScanHistoryItem] {
        let remoteIDs = Set(account.map(\.id))
        let deviceOnly = local.filter { item in
            guard let scanID = item.result?.scanID else { return true }
            return !remoteIDs.contains(scanID)
        }
        return (account + deviceOnly).sorted { ($0.createdAt ?? "") > ($1.createdAt ?? "") }
    }

    func save(result: ScanResult, imageData: Data? = nil, ownerUserID: Int? = nil) throws {
        let (records, imageURL) = try prepareSave(result: result, hasImage: imageData != nil,
                                                  ownerUserID: ownerUserID)
        try FileManager.default.createDirectory(at: storageDirectory, withIntermediateDirectories: true)
        try imageData?.write(to: imageURL, options: [.atomic, .completeFileProtectionUnlessOpen])
        do {
            try writeRecords(records)
        } catch {
            try? FileManager.default.removeItem(at: imageURL)
            throw error
        }
    }

    /// Encodes the small history index on the calling actor, then writes files off the UI thread.
    func saveAsync(result: ScanResult, imageData: Data? = nil, ownerUserID: Int? = nil) async throws {
        let (records, imageURL) = try prepareSave(result: result, hasImage: imageData != nil,
                                                  ownerUserID: ownerUserID)
        let encodedRecords = try JSONEncoder().encode(records)
        let directory = storageDirectory
        let recordsURL = self.recordsURL
        try await Task.detached(priority: .utility) {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try imageData?.write(to: imageURL, options: [.atomic, .completeFileProtectionUnlessOpen])
            do {
                try encodedRecords.write(to: recordsURL, options: [.atomic, .completeFileProtectionUnlessOpen])
            } catch {
                try? FileManager.default.removeItem(at: imageURL)
                throw error
            }
        }.value
    }

    private func prepareSave(result: ScanResult, hasImage: Bool, ownerUserID: Int?) throws -> ([ScanHistoryItem], URL) {
        var records = try readRecords()
        let filename = "\(UUID().uuidString).jpg"
        let imageURL = storageDirectory.appendingPathComponent(filename)
        var record = ScanHistoryItem(
            id: max(Int(Date().timeIntervalSince1970 * 1_000_000), (records.first?.id ?? 0) + 1),
            imageURL: hasImage ? "local-history/\(filename)" : nil,
            originalFilename: result.originalFilename ?? L10n.text("Ảnh kiểm tra"),
            riskScore: result.riskScore,
            riskLevel: result.riskLevel,
            scamCategoryID: result.scamCategoryID,
            extractedText: result.extractedText,
            explanation: result.explanation,
            suggestedAction: result.suggestedAction,
            highlightedRegions: HighlightedRegions(
                terms: result.highlightedTerms,
                visualFlags: result.visualFlags,
                textRiskScore: result.textRiskScore,
                visualRiskScore: result.visualRiskScore,
                imageModelAvailable: result.imageModelAvailable,
                imageModelScore: result.imageModelScore,
                phishVNURLs: result.phishVNURLs,
                analysisBreakdown: result.analysisBreakdown
            ),
            createdAt: ISO8601DateFormatter().string(from: Date()),
            sourceType: result.sourceType,
            result: result
        )
        record.ownerUserID = ownerUserID
        records.insert(record, at: 0)
        return (records, imageURL)
    }

    func deleteHistoryItem(id: Int) async throws {
        let records = try readRecords()
        let ownerID = await MainActor.run { AccountSession.shared.historyOwnerID }
        let removed = Self.visibleRecords(records, ownerUserID: ownerID).first { $0.id == id }
        guard removed != nil else { return }
        try writeRecords(records.filter { $0.id != id })
        removeImage(for: removed)
    }

    func clearHistory() async throws -> Int {
        let records = try readRecords()
        let ownerID = await MainActor.run { AccountSession.shared.historyOwnerID }
        let visible = Self.visibleRecords(records, ownerUserID: ownerID)
        let visibleIDs = Set(visible.map(\.id))
        try writeRecords(records.filter { !visibleIDs.contains($0.id) })
        visible.forEach { removeImage(for: $0) }
        return visible.count
    }

    // MARK: - Persistence Helpers

    private func readRecords() throws -> [ScanHistoryItem] {
        guard FileManager.default.fileExists(atPath: recordsURL.path) else { return [] }
        return try JSONDecoder().decode([ScanHistoryItem].self, from: Data(contentsOf: recordsURL))
    }

    private func readRecordsAsync() async throws -> [ScanHistoryItem] {
        let url = recordsURL
        let data = try await Task.detached(priority: .utility) { () throws -> Data? in
            guard FileManager.default.fileExists(atPath: url.path) else { return nil }
            return try Data(contentsOf: url)
        }.value
        guard let data else { return [] }
        return try JSONDecoder().decode([ScanHistoryItem].self, from: data)
    }

    private func writeRecords(_ records: [ScanHistoryItem]) throws {
        try FileManager.default.createDirectory(at: storageDirectory, withIntermediateDirectories: true)
        let data = try JSONEncoder().encode(records)
        try data.write(to: recordsURL, options: [.atomic, .completeFileProtectionUnlessOpen])
    }

    private func removeImage(for item: ScanHistoryItem?) {
        guard let path = item?.imageURL, path.hasPrefix("local-history/") else { return }
        try? FileManager.default.removeItem(at: storageDirectory.appendingPathComponent(String(path.dropFirst(14))))
    }
}
