"""Build & anonymize the Vietnamese scam & legitimate message corpus.

Produces ``datasets/vietnamese_sms/{full_dataset,train,validation,test}.csv``
with automatic masking of contact/account identifiers and source-grouped splits.
The bundled examples are synthetic fixtures, not collected or human-verified
research data. External data still requires manual privacy and label review.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = PROJECT_ROOT / "datasets" / "vietnamese_sms"

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:3|5|7|8|9)\d{8}(?!\d)")
CCCD_RE = re.compile(r"(?<!\d)0\d{11}(?!\d)")
BANK_ACC_RE = re.compile(r"(?<!\d)\d{9,16}(?!\d)")


def anonymize_vietnamese_text(text: str) -> tuple[str, list[str]]:
    """Replace Vietnamese PII tokens with canonical placeholders."""
    redacted_types: list[str] = []
    out = text

    if EMAIL_RE.search(out):
        out = EMAIL_RE.sub("<EMAIL>", out)
        redacted_types.append("email")
    if URL_RE.search(out):
        out = URL_RE.sub("<URL>", out)
        redacted_types.append("url")
    if PHONE_RE.search(out):
        out = PHONE_RE.sub("<PHONE>", out)
        redacted_types.append("phone")
    if CCCD_RE.search(out):
        out = CCCD_RE.sub("<CCCD>", out)
        redacted_types.append("cccd")
    if BANK_ACC_RE.search(out):
        out = BANK_ACC_RE.sub("<BANK_ACC>", out)
        redacted_types.append("bank_account")

    return out, redacted_types


def _fingerprint(text: str) -> str:
    compact = re.sub(r"\W+", "", text.lower(), flags=re.UNICODE)
    return hashlib.sha256(compact.encode("utf-8")).hexdigest()[:16]


CURATED_SAMPLES: list[tuple[str, str, str, str, str]] = [
    # (split, source, label, scam_type, message)
    # --- TRAIN: LEGITIMATE ---
    ("train", "daily_chat_vn_01", "legitimate", "none", "Tối nay 7h qua quán cũ ăn lẩu nha mọi người, mình đặt bàn rồi."),
    ("train", "daily_chat_vn_01", "legitimate", "none", "Cậu gửi giúp tớ slide bài thuyết trình môn An toàn thông tin trước 5 giờ chiều nhé."),
    ("train", "daily_chat_vn_01", "legitimate", "none", "Mẹ nấu cơm rồi, tan làm về sớm ăn cơm với bố mẹ nha con."),
    ("train", "daily_chat_vn_01", "legitimate", "none", "Chiều nay trời mưa to lắm, nhớ mang áo mưa khi đi học về."),
    ("train", "daily_chat_vn_01", "legitimate", "none", "Cuối tuần này team mình đi chạy bộ ở hồ Gươm lúc 6h sáng không?"),
    ("train", "bank_safety_advisory_01", "legitimate", "none", "Khuyến cáo an toàn từ ngân hàng: Tuyệt đối không cung cấp mã OTP, mật khẩu cho bất kỳ ai kể cả nhân viên ngân hàng."),
    ("train", "bank_safety_advisory_01", "legitimate", "none", "Cảnh báo phòng tránh lừa đảo: Cơ quan Công an không làm việc qua điện thoại và không yêu cầu công dân chuyển tiền để xác minh."),
    ("train", "bank_safety_advisory_01", "legitimate", "none", "Thông báo bảo trì định kỳ hệ thống từ 01:00 đến 03:00 sáng Chủ nhật. Quý khách không cần thực hiện thao tác đăng nhập nào."),
    ("train", "sme_office_vn_01", "legitimate", "none", "Phòng Kế toán gửi biên bản đối chiếu công nợ tháng 11 theo hợp đồng đã ký. Anh chị kiểm tra lại số liệu trên phần mềm nội bộ."),
    ("train", "sme_office_vn_01", "legitimate", "none", "Lịch họp giao ban đầu tuần chuyển sang phòng họp tầng 3 lúc 9h00 thứ Hai, mời trưởng các bộ phận tham dự đầy đủ."),
    ("train", "sme_office_vn_01", "legitimate", "none", "Phòng Nhân sự thông báo lịch khám sức khỏe định kỳ năm nay cho toàn bộ nhân viên công ty vào thứ Sáu tới."),
    ("train", "sme_office_vn_01", "legitimate", "none", "Đơn hàng văn phòng phẩm tháng này đã nhập kho đủ 15 thùng giấy A4, nhờ bộ phận hành chính ký nhận phiếu kho."),
    ("train", "ecommerce_notice_01", "legitimate", "none", "Đơn hàng sách kỹ thuật của bạn đã giao thành công tại quầy lễ tân tòa nhà. Cảm ơn bạn đã mua sắm."),
    ("train", "ecommerce_notice_01", "legitimate", "none", "Lịch hẹn bảo dưỡng xe máy định kỳ của quý khách là 09:30 ngày mai tại cửa hàng chính hãng Quận 3."),
    ("train", "school_notice_01", "legitimate", "none", "Nhà trường thông báo lịch thi cuối kỳ học kỳ 1 đã được đăng tải trên cổng thông tin sinh viên chính thức."),
    ("train", "school_notice_01", "legitimate", "none", "Nhóm đồ án tốt nghiệp họp với giảng viên hướng dẫn vào 14h thứ Năm tại phòng Lab B204."),
    ("train", "utility_info_01", "legitimate", "none", "Thông báo cúp nước tạm thời để sửa chữa đường ống khu vực phường 7 từ 22h đêm nay đến 4h sáng mai."),
    ("train", "utility_info_01", "legitimate", "none", "Bản tin thời tiết: Khu vực Nam Bộ ngày nắng, chiều tối có mưa rào rải rác, nhiệt độ từ 25 đến 33 độ."),
    ("train", "recruitment_legit_01", "legitimate", "none", "Công ty phần mềm tuyển thực tập sinh Python làm việc tại văn phòng Quận 1. Ứng viên nộp CV qua buổi phỏng vấn trực tiếp, không thu bất kỳ khoản phí nào."),
    ("train", "recruitment_legit_01", "legitimate", "none", "Mời bạn tham gia vòng phỏng vấn kỹ thuật vị trí Frontend Developer vào 10h00 sáng thứ Tư tại văn phòng công ty."),

    # --- TRAIN: SCAM ---
    ("train", "scam_otp_bank_01", "scam", "phishing", "Tài khoản ngân hàng của quý khách phát sinh giao dịch bất thường và sẽ bị khóa sau 2 giờ. Truy cập https://vcb-xacminh-baomat.top và nhập mã OTP ngay."),
    ("train", "scam_otp_bank_01", "scam", "phishing", "CẢNH BÁO KHẨN: Thẻ tín dụng bị tạm khóa do chưa cập nhật sinh trắc học. Đăng nhập ngay tại http://capnhat-cccd-online.xyz để cung cấp mật khẩu và mã OTP."),
    ("train", "scam_otp_bank_01", "scam", "phishing", "Ví điện tử thông báo tài khoản bị phong tỏa tạm thời. Vui lòng xác thực tài khoản và gửi số thẻ kèm mã CVV trong 24h."),
    ("train", "scam_otp_bank_01", "scam", "phishing", "Chúc mừng số điện thoại 0912345678 đã trúng thưởng sổ tiết kiệm 100 triệu. Nhấn vào bit.ly/nhan-thuong-vip và nhập mã OTP để nhận tiền."),
    ("train", "scam_police_gov_01", "scam", "impersonation", "Cơ quan điều tra Bộ Công an thông báo ông có liên quan đường dây rửa tiền. Yêu cầu chuyển khoản gấp 50 triệu vào tài khoản tạm giữ 1903888999111 để phục vụ điều tra."),
    ("train", "scam_police_gov_01", "scam", "impersonation", "Viện kiểm sát nhân dân tối cao đã ra lệnh bắt tạm giam và phong tỏa tài khoản của bạn. Liên hệ cán bộ qua Zalo và nộp tiền bảo lãnh ngay lập tức."),
    ("train", "scam_police_gov_01", "scam", "impersonation", "Cục Cảnh sát giao thông thông báo biên lai phạt nguội quá hạn. Đề nghị nộp phạt ngay trong 2 giờ qua đường dẫn lạ nếu không sẽ bị cưỡng chế."),
    ("train", "scam_police_gov_01", "scam", "impersonation", "Cán bộ Cục Thuế thông báo doanh nghiệp còn nợ xấu thuế môn bài. Tải ứng dụng giả mạo và chuyển tiền tất toán hồ sơ trước 17h hôm nay."),
    ("train", "scam_job_task_01", "scam", "job_scam", "Tuyển cộng tác viên làm nhiệm vụ chốt đơn Shopee tại nhà lương 500k/ngày. Nạp tiền 300.000đ kích hoạt tài khoản nhận hoa hồng 20% ngay."),
    ("train", "scam_job_task_01", "scam", "job_scam", "Việc nhẹ lương cao online chỉ cần điện thoại! Làm nhiệm vụ tăng tương tác video, đóng phí đặt cọc 500.000 đồng hoàn gốc kèm tiền hoa hồng trong 5 phút."),
    ("train", "scam_job_task_01", "scam", "job_scam", "Tuyển nhân viên nhập liệu tại nhà, nhận tiền theo ca. Vui lòng chuyển khoản phí dịch vụ mở thẻ thành viên 250k vào STK 0071001234567."),
    ("train", "scam_invoice_sme_01", "scam", "fake_invoice", "Gửi kế toán công ty: Tài khoản ngân hàng chính của nhà cung cấp đang bảo trì, đề nghị chuyển khoản gấp tiền hóa đơn chưa thanh toán 85 triệu sang STK cá nhân mới này ngay trong chiều nay."),
    ("train", "scam_invoice_sme_01", "scam", "fake_invoice", "Thông báo từ đơn vị vận chuyển: Bưu kiện hải quan bị giữ do thiếu phí thông quan. Quý công ty chuyển khoản đặt cọc 4.500.000đ để giải phóng lô hàng."),
    ("train", "scam_invoice_sme_01", "scam", "fake_invoice", "Chào em kế toán, anh Giám đốc đang họp với đối tác nước ngoài không nghe máy được, em chuyển gấp 120 triệu thanh toán đơn hàng vào số tài khoản 998877665544 giúp anh ngay nhé."),
    ("train", "scam_deepfake_call_01", "scam", "impersonation", "Alo mẹ ơi con bị tai nạn cấp cứu ở bệnh viện, điện thoại con hỏng mic nên gọi video hơi mờ, mẹ chuyển tiền gấp 30 triệu vào tài khoản bác sĩ này cứu con với."),
    ("train", "scam_evasion_01", "scam", "phishing", "T4i kho4n ngan hang bi kh0a! Gui m.a o.t.p va c.h.u.y.e.n k.h.o.a.n gap trong 2h de xac minh tk."),
    ("train", "scam_evasion_01", "scam", "impersonation", "B0 C0ng An thong bao l3nh b4t tam giam, yeu cau ck gap vao stk 1029384756 de phuc vu dieu tra."),

    # --- VALIDATION: LEGITIMATE ---
    ("validation", "daily_chat_vn_02", "legitimate", "none", "Sáng mai mình ghé thư viện mượn sách Giải tích, cậu có đi cùng không?"),
    ("validation", "daily_chat_vn_02", "legitimate", "none", "Cảm ơn anh chị đã gửi biên bản cuộc họp hôm qua, em đã lưu vào thư mục dự án."),
    ("validation", "bank_safety_advisory_02", "legitimate", "none", "Lưu ý an toàn bảo mật: Ngân hàng không bao giờ gửi đường link yêu cầu khách hàng nhập mật khẩu hay mã OTP."),
    ("validation", "sme_office_vn_02", "legitimate", "none", "Bộ phận Thu mua gửi bảng báo giá 3 nhà cung cấp thiết bị mạng để Ban Giám đốc xem xét phê duyệt vào tuần sau."),
    ("validation", "sme_office_vn_02", "legitimate", "none", "Nhắc lịch nộp báo cáo tiến độ công việc tháng 12 trước thứ Sáu trên hệ thống quản trị nội bộ."),
    ("validation", "ecommerce_notice_02", "legitimate", "none", "Bạn vừa đặt lịch cắt tóc thành công lúc 18:30 tối thứ Bảy. Hẹn gặp bạn tại tiệm."),

    # --- VALIDATION: SCAM ---
    ("validation", "scam_otp_bank_02", "scam", "phishing", "Hệ thống phát hiện đăng nhập lạ. Tài khoản bị khóa tạm thời, vui lòng đăng nhập tại https://mbbank-baomat247.click và nhập mã OTP xác nhận."),
    ("validation", "scam_police_gov_02", "scam", "impersonation", "Tôi là điều tra viên Công an TP, hồ sơ định danh của anh dính líu vụ án lừa đảo. Chuyển khoản ngay 15 triệu để chứng minh trong sạch."),
    ("validation", "scam_job_task_02", "scam", "job_scam", "Cần tuyển cộng tác viên làm việc tại nhà. Nạp 1.000.000đ làm nhiệm vụ đơn đôi nhận ngay hoa hồng 35% rút về ngân hàng tức thì."),
    ("validation", "scam_invoice_sme_02", "scam", "fake_invoice", "Đề nghị phòng kế toán thanh toán hóa đơn chưa thanh toán quá hạn 42 triệu sang tài khoản thụ hưởng mới trên mã QR đính kèm trong vòng 2 giờ."),
    ("validation", "scam_evasion_02", "scam", "phishing", "Canh bao: tk ngan hang tam khoa, vui long xac thuc tk va gui 0tp ngay lap tuc qua t.me/hotro_nhanh."),
    ("validation", "scam_deepfake_call_02", "scam", "impersonation", "Chị ơi em vừa gọi video Zalo thoáng qua đó mạng yếu quá bị tắt, cho em mượn gấp 10 triệu chuyển vào số tài khoản bạn em 091122334455 chiều em trả ngay."),

    # --- TEST: LEGITIMATE (unseen sources) ---
    ("test", "daily_chat_vn_test", "legitimate", "none", "Hẹn bạn 8 giờ tối nay đi uống cà phê ở đường Nguyễn Huệ nhé."),
    ("test", "daily_chat_vn_test", "legitimate", "none", "Bố vừa tưới cây ngoài sân xong, chiều về nhớ mua thêm một túi đất trồng hoa nha."),
    ("test", "bank_safety_test", "legitimate", "none", "Cảnh báo an toàn: tuyệt đối không cung cấp mã OTP, không chuyển tiền theo yêu cầu của người tự xưng công an hay viện kiểm sát."),
    ("test", "sme_office_test", "legitimate", "none", "Phòng Kế toán thông báo đã hoàn tất chi lương tháng 11 cho toàn thể cán bộ nhân viên công ty."),
    ("test", "sme_office_test", "legitimate", "none", "Biên bản nghiệm thu phần mềm giai đoạn 2 đã có chữ ký số của hai bên, mời anh kiểm tra trên cổng lưu trữ."),
    ("test", "service_info_test", "legitimate", "none", "Hệ thống đào tạo trực tuyến bảo trì nâng cấp máy chủ lúc 00:30 đêm nay. Sinh viên không cần đăng nhập hay đổi mật khẩu."),
    ("test", "community_event_test", "legitimate", "none", "Câu lạc bộ An toàn thông tin tổ chức hội thảo nhận diện lừa đảo trực tuyến miễn phí cho sinh viên vào sáng Chủ nhật."),

    # --- TEST: SCAM (unseen sources) ---
    ("test", "scam_otp_test", "scam", "phishing", "Thông báo khẩn: Tài khoản của bạn sẽ bị khóa vĩnh viễn trong 24h. Nhấn vào https://vietcombank-xacthuc.top để nhập mật khẩu và mã OTP ngay lập tức."),
    ("test", "scam_police_test", "scam", "impersonation", "Bộ Công an thông báo lệnh bắt khẩn cấp do liên quan tài khoản rửa tiền. Yêu cầu chuyển khoản gấp 40 triệu vào tài khoản giám sát để phục vụ điều tra."),
    ("test", "scam_job_test", "scam", "job_scam", "Tuyển cộng tác viên online làm nhiệm vụ đánh giá sản phẩm. Đóng phí đặt cọc 500.000 đồng để mở nhiệm vụ VIP và nhận tiền hoa hồng ngay."),
    ("test", "scam_invoice_test", "scam", "fake_invoice", "Kính gửi bộ phận kế toán, bên giao nhận thông báo hóa đơn chưa thanh toán phí hải quan 18 triệu, đề nghị chuyển tiền gấp vào STK cá nhân trước 16h để nhận hàng."),
    ("test", "scam_bec_ceo_test", "scam", "fake_invoice", "Em kế toán ơi sếp đang ngồi họp kín với đoàn thanh tra, chuyển khoản gấp 65 triệu đặt cọc hợp đồng vào tài khoản này ngay lập tức đừng gọi điện nhé."),
    ("test", "scam_evasion_test_01", "scam", "phishing", "Th0ng ba0: t.a.i k.h.o.a.n bi tam kh0a do giao dich bat thuong, gui m4 0TP xac minh tk ngay!"),
    ("test", "scam_evasion_test_02", "scam", "impersonation", "Vien kiem sat ra l.e.n.h b.a.t va phong toa tk, yeu cau ck gap 25 trieu de xac minh."),
]


def build_dataset(output_dir: Path = DEFAULT_OUT_DIR, external_csv: Path | None = None) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    records: list[dict[str, str | int]] = []
    seen_fingerprints: dict[str, str] = {}
    source_splits: dict[str, str] = {}

    raw_items = list(CURATED_SAMPLES)
    if external_csv and external_csv.is_file():
        with external_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for idx, row in enumerate(reader):
                msg = (row.get("message") or "").strip()
                if not msg:
                    continue
                raw_label = str(row.get("label") or "").strip().lower()
                if raw_label not in {'0', '1', 'legitimate', 'scam', 'spam', 'phishing'}:
                    raise ValueError(f'Unknown label at external row {idx + 2}')
                label = "scam" if raw_label in {"1", "scam", "spam", "phishing"} else "legitimate"
                scam_type = (row.get("scam_type") or ("phishing" if label == "scam" else "none")).strip()
                split = (row.get("split") or '').strip()
                source = (row.get("source") or '').strip()
                if not split or not source:
                    raise ValueError('External CSV requires source and split; do not split related messages by row.')
                raw_items.append((split, source, label, scam_type, msg))

    for index, (split, source, label, scam_type, raw_message) in enumerate(raw_items, start=1):
        if split not in {"train", "validation", "test"}:
            raise ValueError(f"Invalid split '{split}' for sample #{index}")
        if source in source_splits and source_splits[source] != split:
            raise ValueError(f"Data leakage detected: source '{source}' spans multiple splits")
        source_splits[source] = split

        anonymized_msg, _pii = anonymize_vietnamese_text(raw_message)
        fp = _fingerprint(anonymized_msg)
        if fp in seen_fingerprints and seen_fingerprints[fp] != split:
            raise ValueError(f"Duplicate fingerprint across splits in sample #{index}")
        seen_fingerprints[fp] = split

        records.append({
            "message_id": f"VNSCAM-{index:04d}",
            "message": anonymized_msg,
            "label": label,
            "label_id": 1 if label == "scam" else 0,
            "scam_type": scam_type,
            "source": source,
            "collected_at": now_iso,
            "anonymized": "true",
            "verified": "false",
            "origin": "synthetic_fixture" if index <= len(CURATED_SAMPLES) else "external_requires_review",
            "split": split,
        })

    fieldnames = [
        "message_id",
        "message",
        "label",
        "label_id",
        "scam_type",
        "source",
        "collected_at",
        "anonymized",
        "verified",
        "origin",
        "split",
    ]

    def _write_csv(filename: str, subset: list[dict[str, str | int]]) -> None:
        target = output_dir / filename
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(subset)

    _write_csv("full_dataset.csv", records)
    for split_name in ("train", "validation", "test"):
        _write_csv(f"{split_name}.csv", [r for r in records if r["split"] == split_name])

    return {
        "total": len(records),
        "train": sum(1 for r in records if r["split"] == "train"),
        "validation": sum(1 for r in records if r["split"] == "validation"),
        "test": sum(1 for r in records if r["split"] == "test"),
        "output_dir": str(output_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build anonymized Vietnamese scam SMS/message dataset")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--input", type=Path, default=None, help="Optional raw CSV to merge and anonymize")
    args = parser.parse_args()
    summary = build_dataset(output_dir=args.output_dir, external_csv=args.input)
    print(f"Built Vietnamese scam dataset: {summary}")


if __name__ == "__main__":
    main()
