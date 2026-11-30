import UIKit

final class RemoteImageView: UIImageView {

    // MARK: - Properties

    private static let imageCache: NSCache<NSURL, UIImage> = {
        let cache = NSCache<NSURL, UIImage>()
        cache.totalCostLimit = 64 * 1024 * 1024
        cache.countLimit = 24
        return cache
    }()
    private static let thumbnailSize = CGSize(width: 1400, height: 1400)
    private var imageTask: Task<Void, Never>?
    private var representedURL: URL?

    // MARK: - Lifecycle

    deinit {
        imageTask?.cancel()
    }

    // MARK: - Image Loading

    func load(
        url: URL?,
        placeholder: UIImage? = UIImage(systemName: "photo"),
        completion: ((Bool) -> Void)? = nil
    ) {
        imageTask?.cancel()
        representedURL = url
        image = placeholder

        guard let url else {
            completion?(false)
            return
        }
        if let cachedImage = Self.imageCache.object(forKey: url as NSURL) {
            image = cachedImage
            completion?(true)
            return
        }

        imageTask = Task { [weak self] in
            guard let self else { return }

            do {
                let data: Data
                if url.isFileURL {
                    data = try await Task.detached(priority: .utility) {
                        try Data(contentsOf: url)
                    }.value
                } else {
                    let (downloadedData, response) = try await URLSession.shared.data(from: url)
                    guard let httpResponse = response as? HTTPURLResponse,
                          200...299 ~= httpResponse.statusCode else {
                        completion?(false)
                        return
                    }
                    data = downloadedData
                }
                guard !Task.isCancelled, representedURL == url else { return }
                guard let sourceImage = UIImage(data: data) else {
                    completion?(false)
                    return
                }
                // Prepare a bounded bitmap asynchronously before displaying it.
                // Full camera images otherwise decode on the main thread while scrolling.
                let displayedImage = await sourceImage.byPreparingThumbnail(ofSize: Self.thumbnailSize) ?? sourceImage
                guard !Task.isCancelled, representedURL == url else { return }

                // Cache tránh tải lại cùng một thumbnail khi table cell được tái sử dụng.
                let cost = (displayedImage.cgImage?.bytesPerRow ?? 0) * (displayedImage.cgImage?.height ?? 0)
                Self.imageCache.setObject(displayedImage, forKey: url as NSURL, cost: cost)
                image = displayedImage
                completion?(true)
            } catch {
                guard !Task.isCancelled, representedURL == url else { return }
                // Báo thất bại để cell giải thích rõ vì sao ảnh không hiển thị.
                completion?(false)
            }
        }
    }

    func cancelLoading() {
        imageTask?.cancel()
        representedURL = nil
    }
}
