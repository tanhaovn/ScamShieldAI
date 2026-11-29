"""Extract embedded text, OCR scanned pages and QR payloads from PDF files."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.ocr.ocr_service import extract_text
from backend.app.core.config import UPLOAD_DIR
from backend.app.visual.qr_analysis import decode_qr_codes


PDF_TEMP_ROOT = UPLOAD_DIR / ".pdf-temp"


def extract_pdf_content(pdf_path: str, max_pages: int = 10) -> dict:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("Máy chủ chưa cài PyMuPDF để đọc PDF") from exc

    path = Path(pdf_path)
    text_parts: list[str] = []
    qr_values: list[str] = []

    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ValueError("File PDF không hợp lệ hoặc đã bị hỏng") from exc

    page_count = len(document)
    processed_pages = min(page_count, max_pages)
    try:
        if not document.is_pdf:
            raise ValueError("Tài liệu phải là file PDF")
        if document.needs_pass:
            raise ValueError("PDF được bảo vệ bằng mật khẩu. Hãy mở khóa trước khi kiểm tra.")
        PDF_TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="scam-pdf-", dir=PDF_TEMP_ROOT) as temp_dir:
            temp_root = Path(temp_dir)
            for index in range(processed_pages):
                page = document[index]
                embedded_text = (page.get_text("text") or "").strip()
                # Bound raster allocations even for a tiny PDF with huge page
                # dimensions, before requesting a pixmap from MuPDF.
                width, height = page.rect.width, page.rect.height
                if width <= 0 or height <= 0:
                    raise ValueError("Kích thước trang PDF không hợp lệ")
                scale = min(2.0, (16_000_000 / (width * height)) ** 0.5, 8000 / max(width, height))
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                page_image = temp_root / f"page-{index + 1}.png"
                pixmap.save(page_image)

                page_text = embedded_text
                if len(embedded_text) < 30:
                    page_text = extract_text(str(page_image)).strip() or embedded_text
                if page_text:
                    text_parts.append(f"--- Trang {index + 1} ---\n{page_text}")

                qr_values.extend(decode_qr_codes(str(page_image)))
    except (fitz.FileDataError, fitz.EmptyFileError) as exc:
        raise ValueError("Không đọc được nội dung PDF: file không hợp lệ hoặc đã bị hỏng") from exc
    finally:
        document.close()

    return {
        "text": "\n\n".join(text_parts).strip(),
        "qr_codes": list(dict.fromkeys(qr_values)),
        "page_count": page_count,
        "processed_pages": processed_pages,
        "truncated": page_count > max_pages,
    }
