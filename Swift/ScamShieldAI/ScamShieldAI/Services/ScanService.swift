import Foundation

final class ScanService {
    private let apiClient: APIClient

    init(apiClient: APIClient = APIClient()) {
        self.apiClient = apiClient
    }

    func backendIsReady() async throws -> Bool {
        let response: BackendHealth = try await apiClient.request(endpoint: .health)
        return response.status == "ok"
    }

    func fetchCategories() async throws -> [ScamCategory] {
        try await apiClient.request(endpoint: .scamCategories)
    }

    func analyze(imageData: Data, categoryID: Int?) async throws -> ScanResult {
        return try await apiClient.upload(
            endpoint: .checkImage,
            imageData: imageData,
            filename: "scam-check-\(UUID().uuidString).jpg",
            mimeType: "image/jpeg",
            fields: categoryID.map { ["scam_category_id": String($0)] } ?? [:]
        )
    }

    func analyze(text: String, kind: ScanInputKind) async throws -> ScanResult {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return try await apiClient.request(
            endpoint: kind == .url ? .checkURL : .checkText,
            body: [kind == .url ? "url" : "text": value]
        )
    }

    func analyze(document: Data, filename: String) async throws -> ScanResult {
        try await apiClient.upload(endpoint: .checkDocument, imageData: document,
                                   filename: filename, mimeType: "application/pdf")
    }

    func analyzeBatch(input: String) async throws -> BatchResponse {
        try await apiClient.request(endpoint: .batch, body: ["urls": Array(BatchInput.urls(from: input).prefix(50))])
    }

    func sendFeedback(_ feedback: ScanFeedbackRequest) async throws {
        let _: FeedbackResponse = try await apiClient.request(endpoint: .feedback, body: feedback)
    }

    func explain(result: ScanResult, question: String) async throws -> ExplanationFollowupResponse {
        let evidence = (result.visionAnalysis?.explanation_items ?? []).prefix(8).map {
            ExplanationFollowupRequest.Evidence(
                observation: String(($0.observation ?? "").prefix(1000)),
                why_risky: String(($0.why_risky ?? "").prefix(2000))
            )
        }
        let request = ExplanationFollowupRequest(
            question: String(question.trimmingCharacters(in: .whitespacesAndNewlines).prefix(600)),
            language: L10n.language == "en" ? "en" : "vi",
            risk_score: result.riskScore,
            risk_level: result.riskLevel.rawValue,
            source_type: result.sourceType ?? "unknown",
            explanation: String(result.explanation.prefix(8000)),
            extracted_text: String(result.extractedText.prefix(6000)),
            evidence: evidence,
            image_model: result.imageModelAvailable ? ExplanationFollowupRequest.ImageModel(
                label: result.imageModelLabel ?? "",
                score: max(0, min(100, result.imageModelScore)),
                gradcam_target_class: result.imageGradCAM?.available == true ? (result.imageGradCAM?.target_class ?? "") : "",
                gradcam_focus_regions: result.imageGradCAM?.available == true
                    ? Array((result.imageGradCAM?.focus_regions ?? []).prefix(3)).map { String($0.prefix(120)) }
                    : []
            ) : nil
        )
        return try await apiClient.request(endpoint: .explainResult, body: request)
    }

}

struct ExplanationFollowupRequest: Encodable {
    struct Evidence: Encodable {
        let observation: String
        let why_risky: String
    }
    struct ImageModel: Encodable {
        let label: String
        let score: Int
        let gradcam_target_class: String
        let gradcam_focus_regions: [String]
    }
    let question: String
    let language: String
    let risk_score: Int
    let risk_level: String
    let source_type: String
    let explanation: String
    let extracted_text: String
    let evidence: [Evidence]
    let image_model: ImageModel?
}

struct ExplanationFollowupResponse: Decodable {
    let answer: String
    let model: String?
}

/// The input types supported by the same backend as the web app.
enum ScanInputKind: String, CaseIterable, Codable {
    case image, text, url, pdf, batch
    var title: String {
        switch self {
        case .image: return L10n.text("Ảnh")
        case .text: return L10n.text("Tin nhắn")
        case .url: return L10n.text("Liên kết")
        case .pdf: return "PDF"
        case .batch: return L10n.text("Nhiều URL")
        }
    }
    var symbol: String {
        switch self {
        case .image: return "photo.on.rectangle"
        case .text: return "text.bubble"
        case .url: return "link"
        case .pdf: return "doc.richtext"
        case .batch: return "link.badge.plus"
        }
    }
}

private struct BackendHealth: Decodable { let status: String }
