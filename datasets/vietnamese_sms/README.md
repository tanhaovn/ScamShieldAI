# Vietnamese SMS scam dataset

Đặt các file dữ liệu tin nhắn tiếng Việt vào thư mục này, ưu tiên:

- `full_dataset.csv`: toàn bộ dữ liệu để kiểm tra và làm sạch.
- `train.csv`: tập huấn luyện.
- `test.csv`: tập kiểm tra độc lập.

Tối thiểu CSV phải có hai cột:

```text
message,label
```

Trong đó `label = 0` là tin hợp lệ và `label = 1` là spam/lừa đảo. Không đưa
vào dữ liệu còn tên thật, số điện thoại, CCCD, tài khoản ngân hàng hoặc thông
tin cá nhân chưa được ẩn danh.

Hiện có **63 mẫu tổng hợp**: 37 train, 12 validation, 14 test. Đây là dữ liệu
khởi đầu cho kiểm thử/baseline, không phải bộ dữ liệu thu thập từ nạn nhân và
không chứng minh độ chính xác thực tế. `origin=synthetic_fixture`, `verified=false`.
Tên nhóm nguồn của các mẫu tổng hợp chỉ là nhóm kịch bản, không phải nguồn thu
thập độc lập. Cần bổ sung dữ liệu thực được cho phép sử dụng và gán nhãn kiểm chứng.

Tạo lại dữ liệu và huấn luyện:

```powershell
.venv\Scripts\python.exe scripts/build_vietnamese_scam_dataset.py
.venv\Scripts\python.exe -m backend.app.ai.train_vn_text_model
.venv\Scripts\python.exe scripts/evaluate_text_robustness.py
```

Model TF-IDF + LinearSVC hiệu chuẩn dùng train để học/calibrate; validation/test
không được đưa vào fit. Script kiểm tra nhóm nguồn và trùng/gần trùng giữa split.
Model tích hợp vào pipeline như tín hiệu hỗ trợ, không tự kết luận an toàn.

Nhập CSV ngoài bằng `--input`: bắt buộc `source`, `split` và nhãn hợp lệ; các mẫu
cùng nguồn không được chia sang nhiều split. Script chỉ tự che email, URL, số
điện thoại, CCCD và số tài khoản theo mẫu; **vẫn cần kiểm tra thủ công tên riêng
và các dữ liệu nhận diện khác**. Không tự nâng `verified` sau khi che dữ liệu.

Đánh giá robustness có nguyên bản, bỏ dấu, chèn ký tự ẩn và tách chữ bằng dấu chấm;
đầu ra mặc định `.codex-work/text-robustness.json`. Muốn kết luận chất lượng cần
chạy trên tập kiểm tra thực độc lập, không sửa luật theo test rồi báo là tổng quát hóa.
