# Đối chiếu iOS với web và backend

Mốc mã nguồn: nhánh `tanhaovn`, commit `134351e` (30/11/2026). Ứng dụng Swift dùng cùng API FastAPI với frontend React.

| Chức năng | iOS | Backend |
| --- | --- | --- |
| Quét ảnh/QR | Chọn ảnh, chụp ảnh hoặc dán ảnh; gửi `file` và danh mục trong multipart form | `POST /check-image` |
| Tin nhắn, URL, PDF | Phân tích và xem bằng chứng | `POST /check-text`, `/check-url`, `/check-document` |
| Nhiều URL | Kiểm tra hàng loạt và xuất CSV | `POST /check-urls-batch` |
| Kết quả | Điểm, giải thích, Grad-CAM, AI thị giác, OCR/QR, phản hồi, báo cáo PDF | Phản hồi quét; `POST /scan-feedback` |
| Hỏi AI | Hỏi tiếp về kết quả; chỉ gửi văn bản khi người dùng đặt câu hỏi | `POST /explain-result` |
| Tài khoản thường | Đăng nhập tài khoản đã tạo trên web, sửa tên; lịch sử theo tài khoản | `POST /login`, `GET/PATCH /me`, `GET /scan-history` |
| Admin | Đăng nhập và tám mục quản trị trong app | `POST /admin/login` và các API Admin |

## Khác biệt có chủ ý

- iOS dùng tab bar, bộ chọn ảnh/tệp và bảng chia sẻ của hệ thống. Các biểu đồ và thống kê nằm trong tab Tổng quan; web có trang Thống kê riêng.
- Lịch sử khách trên iPhone được lưu trong Application Support; lịch sử khách trên web được lưu trong `localStorage` của trình duyệt. Hai kho này không tự đồng bộ. Bản sao iPhone của tài khoản đã đăng nhập được tách theo ID để không hiện sau khi đăng xuất.
- Backend hiện giữ ảnh tải lên sau quét thành công, kể cả ảnh khách, và trả đường dẫn `/uploads/...`; iOS hiển thị rõ điều này trước khi gửi và trong trang Quyền riêng tư. Xóa lịch sử trên iPhone không xóa ảnh hoặc lịch sử máy chủ. Cần hỗ trợ từ phía backend nếu muốn tự xóa dữ liệu máy chủ.
- URL backend mặc định của bản Debug nằm trong `Constants.swift` và hiện dùng tunnel HTTPS trên cả Simulator và iPhone. Release cần cấu hình HTTPS ổn định bằng `SCAMSHIELD_API_BASE_URL`.

## Kiểm tra

Chạy `bash Swift/ScamShieldAI/Checks/run_checks.sh` để kiểm tra hợp đồng request/response và lịch sử cục bộ. Chạy `xcodebuild` như trong [README.md](README.md) để kiểm tra build Simulator. Các dịch vụ Gemini, Safe Browsing, camera thật và backend production vẫn cần kiểm tra với cấu hình phát hành tương ứng.
