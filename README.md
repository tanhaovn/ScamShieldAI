---
title: Scam Shield AI
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# Vietnamese Scam Detection - Multi-source Scanner

Hệ thống hỗ trợ phát hiện dấu hiệu lừa đảo tiếng Việt từ ảnh, mã QR, tin nhắn,
URL và tài liệu PDF. Khách có thể dùng ngay và lưu lịch sử trong `localStorage`;
người dùng đăng nhập được lưu lịch sử riêng theo tài khoản trong database.

## Cấu trúc project

```
scam-detector/
├── backend/app/             # FastAPI, AI/OCR, risk engine và database
├── frontend-react/          # React + Vite frontend
├── models/                  # Model đã huấn luyện và metrics
├── datasets/                # Dữ liệu nghiên cứu/tham chiếu
├── database/                # Schema và tài nguyên database
├── tests/                   # Test tự động và fixture
├── scripts/                 # Script đánh giá, kiểm thử và chuẩn bị dữ liệu
├── tessdata/                # Dữ liệu ngôn ngữ Tesseract
├── Dockerfile
├── render.yaml
├── requirements.txt
└── .env.example
```

### Cấu trúc backend

```text
backend/app/
├── main.py                 # Khởi tạo FastAPI, middleware và static files
├── api/
│   ├── router.py           # Đăng ký toàn bộ feature router
│   ├── dependencies.py     # Dependency xác thực dùng chung
│   └── routers/            # auth, scans, history, feedback, devices, admin, system
├── core/                   # Cấu hình môi trường và bảo mật JWT/mật khẩu
├── schemas/                # Pydantic request schemas theo từng chức năng
├── services/               # Pipeline phân tích, runtime info và khởi tạo dữ liệu
├── db/                     # SQLAlchemy engine, session và ORM models
├── ai/                     # Model ảnh, URL, VLM và domain intelligence
├── ocr/                    # OCR và đánh dấu vùng đáng ngờ
├── risk/                   # Chấm điểm và tạo giải thích
├── visual/                 # EXIF, ELA, deepfake và QR
├── document/               # Xử lý PDF
└── evaluation/             # Benchmark/regression detector
```

Các URL API cũ được giữ nguyên sau khi tách router. Swagger nhóm API theo chức
năng tại `http://127.0.0.1:8000/docs`.

## Cài đặt

### Cách nhanh trên Windows

- Lần đầu: nhấp đúp `SETUP_PROJECT.bat`.
- Mỗi lần mở dự án: nhấp đúp `START_PROJECT.bat`.
- Script tự mở backend, frontend và trang web `http://127.0.0.1:5173/`.
- Để tắt: đóng hai cửa sổ **Scam Detector - Backend** và **Scam Detector - Frontend**.

Nếu dùng dòng lệnh:

```bat
cd /d D:\scam-detector
START_PROJECT.bat
```

Các bước bên dưới dành cho trường hợp cần cài hoặc chạy thủ công.

### 1. Cài MySQL và tạo database

Local mặc định dùng SQLite tại `scam_detector.db`, nên có thể bỏ qua bước MySQL.
Chỉ chạy lệnh dưới đây nếu chủ động cấu hình dùng MySQL.

```bash
mysql -u root -p < database/schema.sql
```

### 2. Cài Tesseract OCR + gói tiếng Việt (bắt buộc cho OCR)

Ubuntu/Debian:

```bash
sudo apt-get install tesseract-ocr tesseract-ocr-vie
```

macOS:

```bash
brew install tesseract tesseract-lang
```

### 3. Cài Python packages

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Cấu hình kết nối DB

```bash
cp .env.example .env
# sửa .env với thông tin MySQL thật của bạn
```

### 5. Chạy server

```bash
uvicorn backend.app.main:app --reload
```

Server chạy tại `http://localhost:8000`. Xem docs tự động (Swagger UI) tại
`http://localhost:8000/docs`.

### 6. Tài khoản khách, người dùng và Admin

- Vai trò Admin có phạm vi quản trị tài khoản, dữ liệu, cảnh báo và bộ dữ liệu
  huấn luyện AI. Hiện giao diện có dữ liệu huấn luyện, mô hình AI, đánh giá,
  từ khóa, phản hồi, thiết bị, nhật ký và quản lý tài khoản. Cảnh báo hiện được
  quản lý qua từ khóa và phản hồi.
- **Quản trị tài khoản → Người dùng, SME & phân quyền**: tìm/lọc tài khoản,
  đổi nhóm quyền giữa người dùng cá nhân, doanh nghiệp SME và Admin; khóa/mở khóa.
  Thay đổi được kiểm tra ở backend, có hiệu lực với cả token đã cấp và ghi vào
  nhật ký hệ thống. Không thể tự khóa hoặc tự thu hồi quyền Admin đang sử dụng.
  Quyền thành viên trong từng doanh nghiệp vẫn theo cơ chế thành viên hiện có.
- Khách có thể kiểm tra ngay, không cần đăng nhập; kết quả lưu bằng `localStorage`
  trên trình duyệt hiện tại.
- Người dùng có thể đăng ký/đăng nhập. Kết quả ảnh, tin nhắn, URL và PDF sau khi
  đăng nhập được lưu theo `user_id` và xem lại tại trang Lịch sử.
- Lịch sử khách không đồng bộ sang trình duyệt hoặc thiết bị khác.
- Chỉ Admin được truy cập Dataset, AI Models, đánh giá và system logs.
- Tài khoản mặc định cho môi trường demo được tạo lúc backend khởi động; hãy đổi
  mật khẩu và `JWT_SECRET` trước khi triển khai thật.
- Tài khoản admin chỉ được tạo nếu email cấu hình chưa tồn tại. Khởi động lại
  không đặt lại mật khẩu, mở khóa tài khoản hoặc đổi quyền tài khoản có sẵn.

### Chạy online trên Windows

Nhấp đúp `START_ONLINE.bat` hoặc chạy `.\START_ONLINE.bat` trong PowerShell.
Script build giao diện,
chờ backend sẵn sàng, rồi tạo link HTTPS cố định bằng ngrok. Giữ cửa sổ mở để duy trì
link; nhấn Ctrl+C để dừng.

Thiết lập lần đầu: tải ngrok Windows từ https://ngrok.com/download và đặt
`ngrok.exe` tại thư mục dự án (hoặc cài vào PATH). Đăng nhập tài khoản ngrok Free,
lấy authtoken tại https://dashboard.ngrok.com/get-started/your-authtoken và lưu
`NGROK_AUTHTOKEN=...` trong `.env` riêng. Không gửi token lên chat hoặc commit token.
Ngrok tự chọn dev domain cố định của tài khoản; có thể đặt `NGROK_DOMAIN` trong
`.env` bằng domain được cấp tại https://dashboard.ngrok.com/domains.
Máy phải bật, có Internet và giữ cửa sổ chạy. Gói Free giới hạn 1 GB dữ liệu ra
và 20.000 HTTP request/tháng; trình duyệt có thể hiện trang Visit Site của ngrok.

Nếu khởi động lỗi, xem thông báo trong cửa sổ và hai file
`runtime/online-backend.log`, `runtime/online-ngrok.log`.

Để chạy chế độ Cloudflare Quick Tunnel cũ, dùng
`.\START_ONLINE.bat --provider cloudflare` (cần `cloudflared.exe`); chế độ này
dùng log `runtime/online-cloudflared.log` và link thay đổi mỗi lần chạy.
Nếu báo `lookup api.trycloudflare.com: no such host`, kiểm tra kết nối và DNS.

Nếu Cloudflare trả `429 ... Tunnelstore request failed` hoặc lỗi `5xx` lúc cấp link, script sẽ
chờ và tự động xin lại link Cloudflare, không mở localhost hay chuyển sang local.
Script lưu khoảng nghỉ 5 phút tại `runtime/cloudflare-cooldown.json` để tránh
xin link liên tục; đây không phải cam kết Cloudflare sẽ phục hồi sau 5 phút.
Giữ cửa sổ mở để script tự thử lại, nhấn Ctrl+C để dừng. Trình duyệt chỉ mở
khi có link HTTPS Cloudflare. Quick Tunnel là link thử nghiệm; dùng Cloudflare Tunnel
có tài khoản và tên miền cố định nếu cần vận hành ổn định.

## Test nhanh

```bash
curl -X POST "http://localhost:8000/check-image" \
  -F "file=@/duong/dan/anh_hoa_don.jpg"
```

Các nguồn đầu vào khác:

```bash
curl -X POST "http://localhost:8000/check-text" \
  -H "Content-Type: application/json" \
  -d '{"text":"Tài khoản sẽ bị khóa, hãy xác minh OTP ngay..."}'

curl -X POST "http://localhost:8000/check-url" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com/login"}'

curl -X POST "http://localhost:8000/check-document" \
  -F "file=@/duong/dan/giay_bao_thanh_toan.pdf"
```

- Ảnh được OCR và tự động giải mã QR; nội dung QR không bị mở tự động.
- PDF tối đa 15 MB và xử lý 10 trang đầu. PDF có lớp chữ được trích trực tiếp;
  PDF scan được chuyển thành ảnh để OCR và quét QR.

### Kiểm tra nội dung bên trong đường link

`POST /check-url` mở trang bằng Chromium riêng, chạy JavaScript để lấy tiêu đề,
mô tả, văn bản và biểu mẫu đang hiển thị thực tế. Nội dung sau khi render được
phân tích cùng URL bằng risk engine hiện có, kiểm tra biểu mẫu và trả về
`webpage` với ảnh chụp, chuỗi chuyển hướng, thời gian kiểm tra và giới hạn thu thập.
Ảnh và nội dung này cũng xuất hiện khi xem lại kết quả trong Lịch sử.
API kiểm tra URL hàng loạt vẫn chỉ phân tích URL, không tải từng website.

Cài bộ chụp ảnh cho môi trường có sẵn (script SETUP_PROJECT và Docker đã bao gồm):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

Máy chủ thực hiện GET tới website được gửi kiểm tra và tài nguyên CSS/ảnh của nó;
website có thể ghi nhận IP của máy chủ và URL được yêu cầu. Không gửi URL chứa
token hoặc liên kết thực hiện thao tác riêng tư. Chỉ cho phép HTTP/HTTPS công khai
trên cổng 80/443; địa chỉ nội bộ bị chặn ở mỗi lần chuyển hướng và tải tài nguyên.
Kết nối được ghim vào IP đã kiểm tra để tránh DNS rebinding.

Ảnh chụp và văn bản được lấy từ cùng một trang sau khi tải JavaScript/API GET.
Trình duyệt không đăng nhập/gửi biểu mẫu; POST, iframe, service worker, worker,
WebSocket, WebRTC và WebTransport bị chặn. Mọi HTTP GET đi qua transport ghim IP
(không dùng kết nối mạng trực tiếp của Chromium), bao gồm chuyển hướng do script.
Ảnh rộng 1280 px, chiều cao tối đa 2400 px; có thể xem bản lớn bằng cách bấm ảnh.
Giới hạn 120 request và 24 MB mỗi lượt render, tối đa 2 MB mỗi tài nguyên sau giải nén;
tối đa 4 tài nguyên được tải đồng thời qua transport kiểm tra IP.
Cookie ẩn danh do JavaScript tạo trong phiên Chromium cách ly được dùng cho các lần
tải tiếp theo; không sử dụng cookie hoặc phiên đăng nhập của người dùng.
Website cần đăng nhập, CAPTCHA hoặc API POST có thể hiển thị thiếu nội dung.
Khi không đọc được trang, kết quả báo chưa đủ dữ liệu và yêu cầu kiểm tra thêm;
không coi lỗi tải trang hoặc thiếu cảnh báo là bằng chứng an toàn.
Lỗi tải trang không tự cộng điểm 25 hay 8. Khi thiếu nội dung và chưa có dấu hiệu
rủi ro đủ mạnh, giao diện hiển thị “Chưa đủ dữ liệu” thay điểm số tổng thể.
Link PDF, ảnh, JSON và tệp được phân loại riêng; không giả định mọi URL có giao diện HTML.

### Kiểm tra âm thanh và video

Trên Windows, nhận diện vùng lời nói dùng ONNX trong tiến trình cách ly để tránh
lỗi DLL khi người dùng đã chạy mô hình văn bản/ảnh trước đó. Backend Whisper cũng
chạy trong tiến trình riêng; Qwen3-ASR vẫn được giữ cache trong backend. Nếu runtime
phụ lỗi, API trả lỗi xử lý thay vì để lỗi native làm dừng toàn bộ máy chủ.
Thiếu lời nói hoặc thiếu khung hình không tự cộng 25 điểm: nếu chưa có bằng chứng
rủi ro đáng kể, kết quả hiển thị “Chưa đủ dữ liệu” và yêu cầu xác minh thêm.

Tab **Âm thanh & Video** nhận MP3, WAV, M4A, MP4, MOV, WEBM, OGG, FLAC, MKV,
tối đa 30 MB và 3 phút. API `POST /check-media` nhận multipart `file`.
Giao diện dùng `POST /media-jobs` để nhận mã xử lý ngay sau khi tải file, rồi
thăm dò `GET /media-jobs/{job_id}` bằng header `X-Scan-Token`. Khi đăng nhập,
cả token phiên xử lý và đúng tài khoản ban đầu đều được yêu cầu để lấy kết quả.
Luồng này tránh giữ một kết nối HTTP dài khi CPU đang chép lời qua Cloudflare.
Tiến trình báo giai đoạn xử lý và số đoạn đã nhận dạng; giao diện thử lấy lại
tiến trình khi mất mạng tạm thời và không tự tải lại file.

Hàng đợi hiện chạy trong bộ nhớ của **một backend process**, tối đa hai file đang
chạy/chờ; kết quả giữ tối đa 30 phút và 20 lượt đã hoàn tất. Khởi động lại backend
sẽ làm mất phiên xử lý chưa lấy về. Kết quả tài khoản được ghi lịch sử một lần
khi công việc hoàn tất; file gốc không được lưu lâu dài. Không dùng nhiều Uvicorn
workers cho luồng này trước khi chuyển hàng đợi/trạng thái sang kho dữ liệu chung.
Máy chủ giải mã bằng PyAV, dùng faster-whisper chép lời tiếng Việt trên CPU,
phân tích nội dung cùng risk engine và các quy tắc thao túng hội thoại.
Kết quả gồm bản chép lời có mốc thời gian, câu trích dẫn, lý do cảnh báo và
khuyến nghị tạm dừng để xác minh khi phát hiện yêu cầu nhạy cảm.

Chuẩn bị mô hình trước khi chạy (lần đầu cần mạng để tải model):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts/cache_speech_model.py
```

Ở chế độ Whisper, `SPEECH_MODEL=small` là mặc định; model được lưu tại `models/speech`.
Để dùng Qwen3-ASR-0.6B INT8 cho tiếng Việt trên CPU Windows/Linux:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts/cache_speech_model.py --backend qwen3-onnx
```

Đặt `SPEECH_BACKEND=qwen3-onnx` trong `.env` rồi khởi động lại backend.
Trọng số ONNX được phân phối trong bản phát hành Sherpa-ONNX chính thức
`sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25`, chuyển từ Qwen3-ASR gốc;
không phải bản tối ưu Snapdragon. Không tự đổi sang Whisper khi Qwen thiếu model.
Mốc nghe lại của Qwen theo đoạn nói đã tách bằng Silero VAD, không phải căn chỉnh
từng từ tiếng Việt. Hệ thống không tự sửa OTP, số tiền hay số tài khoản bằng LLM.
Tên model thực tế được trả trong `media_analysis.transcription_model` và hiện trên giao diện.
Có thể đặt lại `SPEECH_BACKEND=whisper` để so sánh với model cũ.

Thị giác video: ứng viên để đánh giá tiếp là `Qwen/Qwen3-VL-2B-Instruct`
(đọc chữ, hiểu ảnh/chuỗi khung hình). Đây không phải bộ phát hiện deepfake.
Không nạp thêm VLM lớn đồng thời với ASR trên máy CPU 8 GB khi chưa đo bộ nhớ;
nên chạy dịch vụ thị giác riêng hoặc máy có GPU. Video hiện tại được tách âm thanh
để chép lời, chưa đưa hình ảnh từng khung vào VLM.

Chép lời chạy cục bộ. Không lưu file âm thanh/video gốc trong uploads/database;
chỉ lưu bản chép lời và bằng chứng theo cơ chế lịch sử khách/tài khoản hiện có.
Nghe lại từ mốc thời gian chỉ khả dụng khi file còn được chọn trong lượt kiểm tra.

Đây là phân tích **bản ghi tải lên**, chưa tích hợp cuộc gọi Zoom/Meet/Teams trực tiếp.
Deepfake giọng nói/khuôn mặt trả về `not_assessed`, không suy luận từ nội dung lời nói.
Quy tắc đổi tài khoản/bỏ phê duyệt chỉ là dấu hiệu cần kiểm tra; chưa xác nhận vi phạm
chính sách doanh nghiệp khi chưa có chính sách cấu hình. Chép lời có thể sai hoặc
bỏ sót; phải nghe lại bằng chứng và đo độ chính xác trên dữ liệu độc lập trước khi
dùng điểm số để tự động quyết định giao dịch.

Kết quả khách do frontend lưu trong `localStorage`. Người dùng hoặc Admin đã đăng
nhập lấy lịch sử tài khoản bằng JWT:

```bash
curl -H "Authorization: Bearer <ADMIN_JWT>" \
  "http://localhost:8000/history/1"
```

## Black-box regression

Bộ black-box gọi ứng dụng đang chạy hoàn toàn qua HTTP, bao phủ system API,
validation, text, URL, xác thực/phân quyền, admin, feedback, PDF, ảnh và truy cập
đồng thời cơ bản:

```powershell
python scripts/run_black_box_suite.py `
  --base-url http://127.0.0.1:8765 `
  --admin-email <admin-email> `
  --admin-password <admin-password> `
  --json-out .pytest-work/black-box-results.json
```

Script xuất kết quả chi tiết ra file JSON được truyền qua `--json-out`.
Mặc định bộ kiểm tra chấp nhận phản hồi 503 có thông báo rõ ràng khi Gemini chưa
khả dụng. Thêm `--require-external-ai` nếu cần kiểm tra bắt buộc Gemini trả lời.

Để chạy unit/regression tests, cài `pip install -r requirements-dev.txt`, rồi chạy
`python -m pytest -q`. Chạy `npm test` trong `frontend-react` cho frontend.
Pytest dùng database và thư mục upload riêng trong
`.codex-work/tests`, không ghi tài khoản hoặc ảnh thử vào dữ liệu ứng dụng thật.
GitHub Actions kiểm tra backend, frontend và build frontend mỗi lần push hoặc mở
pull request. Dockerfile đóng gói backend, frontend đã build, model và OCR trong
cùng một ứng dụng; `render.yaml` khai báo dịch vụ cùng PostgreSQL.

## Đánh giá phục vụ nghiên cứu

Vào **Quản trị dữ liệu → Đánh giá mô hình**:

- **Explanation Usefulness** lấy từ phiếu chấm 1–5 thật của người dùng đã đăng
  nhập trên lượt kiểm tra thuộc tài khoản đó. Có điểm trung bình, phân bố, số
  người/lượt kiểm tra và điểm chuẩn hóa `(trung bình − 1) / 4`. Chưa có phiếu
  thì hiển thị chưa có đánh giá. Đây là phản hồi tự nguyện gộp nhiều phiên bản,
  chưa phải thí nghiệm người dùng có kiểm soát và không tự gắn với model cụ thể.
- **Báo cáo nghiên cứu** nhập dự đoán từng mẫu, tính lại Macro-F1, Recall,
  False Alarm Rate, ma trận nhầm lẫn và chỉ số từng lớp. Lưu nguồn, dấu vân tay
  dữ liệu/dự đoán, phiên bản do bên tạo báo cáo cung cấp và xuất JSON đầy đủ.
- **13 ca hồi quy** vẫn chạy riêng. Số liệu cũ/nhập tay được gắn là tham chiếu
  chưa xác minh; script seed không còn tạo điểm giải thích hoặc lịch sử giả.

Chạy pipeline văn bản/URL trên CSV có nhãn (không huấn luyện hoặc chỉnh ngưỡng):

```powershell
.venv\Scripts\python.exe scripts/run_research_evaluation.py `
  --dataset datasets/vietnamese_sms/test.csv `
  --training-dataset datasets/vietnamese_sms/train.csv `
  --source "Vietnamese SMS synthetic test split" `
  --provenance synthetic_fixture `
  --out reports/research-sms-predictions.json
```

Nhập **research-sms-predictions.json** vào trang Admin. File `.report.json`
đi kèm là báo cáo đọc trực tiếp, không phải tệp nhập. CSV yêu cầu `split=test`,
`content` hoặc `message`/`url`, nhãn `expected`/`label`/`label_id`; nên có `id`,
`source`, `origin`, `kind` (text/url). Nhãn nhị phân: 0/legitimate/an_toan và
1/scam/phishing/nguy_hiem. Thêm `--label-scheme three_class` khi có nhãn đủ ba
mức an_toan/nghi_ngo/nguy_hiem. Binary gộp nghi_ngo và nguy_hiem thành cảnh báo.
Recall = TP/(TP+FN); FAR = FP/(FP+TN). Thiếu mẫu số hoặc thiếu một lớp nhãn thật
để tính Macro-F1 thì báo chưa xác định, không biến thành 0%.

Script từ chối mẫu trùng và trùng nội dung chuẩn hóa với CSV huấn luyện được
cung cấp; kiểm tra này không loại trừ gần trùng hoặc rò rỉ theo nguồn. Dữ liệu
SMS sẵn có là tổng hợp, không chứng minh hiệu quả ngoài thực tế. Với dữ liệu
ngoài dùng `external_unverified` hoặc `declared_holdout`; hệ thống không tự xác
nhận tính độc lập. Cần giữ tập test tách khỏi việc điều chỉnh mô hình/quy tắc.

Các pipeline ảnh/tài liệu/media có thể xuất dự đoán theo schema API
`POST /research-evaluations`: dataset_name, source, provenance, label_scheme,
detector_version và cases gồm id, kind, expected, predicted, source,
sample_sha256 (SHA-256 nội dung mẫu). API không nhận điểm tổng hợp nhập sẵn;
chỉ lưu nhãn và hash, không lưu nội dung mẫu thô. Chi tiết định dạng có trong
`/docs`. Cơ chế này không tự chạy pipeline ảnh/tài liệu/media từ CSV.

## Về phần "kiểm tra ảnh giả mạo" (visual forensics)

Endpoint `/check-image` giờ trả về **2 điểm rủi ro riêng biệt**, cộng lại thành
`risk_score` tổng:

- `text_risk_score`: dựa trên NỘI DUNG CHỮ trong ảnh (OCR + từ khóa lừa đảo)
- `visual_risk_score`: dựa trên BẢN THÂN TẤM ẢNH có dấu hiệu bị giả mạo không, gồm:
  - **EXIF**: ảnh có dấu vết qua phần mềm chỉnh sửa (Photoshop, Canva...) không
  - **ELA (Error Level Analysis)**: có vùng nào trong ảnh bị dán đè/chỉnh sửa cục
    bộ không (vd: sửa số tiền trong ảnh chuyển khoản). **Lưu ý: cần ảnh JPEG có
    texture thật để chính xác — ảnh nền phẳng/đơn giản sẽ không cho tín hiệu tốt.**
  - **Deepfake detection**: có 2 chế độ:
    - _Model thật_ (khuyên dùng): cần cài `transformers` + `torch` và có mạng để
      tải model lần đầu. Bỏ comment 2 dòng cuối trong `requirements.txt`.
    - _Heuristic fallback_ (mặc định khi chưa cài model thật): phân tích miền tần
      số FFT, **độ tin cậy THẤP, dễ báo sai (false positive) với ảnh có nhiều cạnh
      sắc như văn bản/đồ họa**. Chỉ nên dùng để demo/test nhanh, KHÔNG dùng làm căn
      cứ kết luận cuối trong sản phẩm thật.

### Giải thích dự đoán ResNet18 bằng Grad-CAM

Khi model ảnh khả dụng, `/check-image` dùng `pytorch-grad-cam` trên lớp tích chập
cuối `model.layer4[-1]` và đầu ra của lớp được ResNet18 dự đoán (`phishing` hoặc
`legitimate`). API trả thêm
`image_model_gradcam.image_url`; giao diện hiển thị ảnh gốc cạnh bản đồ nhiệt để
cho biết vùng nào đóng góp mạnh vào điểm phishing. Vùng đỏ/vàng chỉ thể hiện nơi
model tập trung, không phải bounding box vật thể và không tự chứng minh ảnh là
lừa đảo. OCR/highlight vẫn là lớp giải thích riêng cho nội dung chữ.

Thư viện tham khảo: https://github.com/jacobgil/pytorch-grad-cam (MIT). Nếu dùng
trong báo cáo nghiên cứu, trích dẫn theo hướng dẫn của dự án thư viện.

### Giải thích ngữ nghĩa bằng Vision-Language Model

Grad-CAM chỉ định vị pixel tác động đến lớp ResNet18; nó không tự hiểu một vùng
chứa con chó, biểu mẫu đăng nhập hay yêu cầu chuyển tiền. Để có lời giải thích
"tại sao", backend có thể gửi **ảnh gốc + ảnh Grad-CAM** cho một VLM và yêu cầu
trả về bằng chứng có cấu trúc: chi tiết quan sát được, vị trí và cơ chế rủi ro.

```env
USE_VLM_ANALYZER=true
VLM_MODEL_ID=HuggingFaceTB/SmolVLM-500M-Instruct
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_VISION_MODEL=gemini-3.5-flash-lite
VLM_DEVICE=auto
```

Lần chạy đầu sẽ tải model từ Hugging Face. Có thể thay bằng một model VLM mạnh
hơn nếu máy có đủ RAM/GPU. Khi VLM chưa bật hoặc nạp thất bại, API vẫn dùng luật
để tính điểm dự phòng nhưng giao diện **không trình bày câu luật đó như lời giải
thích của AI**; nó báo rõ rằng chỉ có bản đồ Grad-CAM, chưa có giải thích ngữ nghĩa.

## Roadmap nâng cấp

1. **Risk engine**: thay rule-based bằng model ML thật (fine-tune PhoBERT trên
   dữ liệu lừa đảo tiếng Việt đã gán nhãn) — giữ nguyên interface `analyze_text()`
   nên không cần đổi phần còn lại của hệ thống.
2. **OCR**: cân nhắc chuyển từ Tesseract sang PaddleOCR nếu độ chính xác tiếng
   Việt chưa đủ tốt.
3. **Visual forensics**: thêm module kiểm tra layout/metadata cho hóa đơn giả,
   và model phát hiện deepfake cho ảnh chân dung.
4. **Guest storage**: bổ sung nút xuất/nhập lịch sử cục bộ nếu cần chuyển dữ liệu
   giữa hai thiết bị.
5. **Từ khóa động**: chuyển `SCAM_KEYWORDS` từ hardcode sang load từ bảng
   `scam_keywords` trong MySQL để admin cập nhật được qua dashboard.

## Dataset cần bổ sung

Các luồng QR và PDF hiện tại là bài toán **giải mã/trích xuất**, không cần
dataset mới để chạy. PhishVN đã đảm nhiệm lớp phân tích cấu trúc URL. Dataset
quan trọng nhất cần bổ sung tiếp theo là tập tin nhắn lừa đảo tiếng Việt đã gán
nhãn để thay dần Risk Engine rule-based bằng model NLP.

Schema CSV khuyến nghị:

```text
message_id,message,label,scam_type,source,collected_at,anonymized,verified,split
```

- `label`: `legitimate` hoặc `scam`.
- `scam_type`: giả ngân hàng, giả công an, tuyển dụng, đầu tư, giao hàng, OTP...
- Bắt buộc ẩn danh số điện thoại, tài khoản ngân hàng, CCCD, email và tên thật.
- Chia train/validation/test theo nguồn hoặc thời gian; không để tin gần trùng
  lặp xuất hiện ở cả train và test.
- Dataset hóa đơn/biên lai chỉ cần khi muốn huấn luyện hoặc đo chính xác OCR;
  nó không tự giúp phân loại hóa đơn có phải lừa đảo hay không.

## Phân tích URL trong nội dung OCR bằng PhishVN

Backend tích hợp **PhishVN v3.1.0** theo đúng phạm vi của bộ dữ liệu:

1. Tesseract trích văn bản từ ảnh.
2. `phishvn_url_model.py` tìm URL/tên miền trong văn bản OCR.
3. Mỗi URL được chuyển thành 21 đặc trưng lexical theo schema CompPhish.
4. HistGradientBoosting dự đoán mức phishing/abuse và trả về URL, xác suất,
   điểm rủi ro cùng các dấu hiệu dễ hiểu cho giao diện.
5. Risk Engine từ khóa hiện tại tiếp tục phân tích câu tiếng Việt; PhishVN không
   được dùng như một model phân loại SMS/email vì bản phát hành này chỉ có nhãn URL.

Model tham chiếu có sẵn tại
`datasets/phishvn/p1a_results_bundle/models/HistGB_seed0.joblib`.
Để huấn luyện lại theo official gold/silver temporal split:

```bash
python -m backend.app.ai.train_phishvn_url_model
```

Model mới được lưu tại `models/phishvn_url_histgb.joblib` và sẽ được backend ưu
tiên tự động. Có thể chỉ định model khác bằng `PHISHVN_MODEL_PATH`.

Lưu ý: điểm model là tín hiệu cảnh báo, không phải bằng chứng chắc chắn. Dataset
có cả credential phishing và các dạng abuse khác; ngưỡng ứng dụng được đặt bảo
thủ để giảm cảnh báo sai.

Nguồn dữ liệu: **PhishVN v3.1.0**, DOI `10.17632/b97hxbxtpd.4`, giấy phép CC BY 4.0.

## Đối chiếu nguồn độc lập bằng Google Safe Browsing

Backend có thể đối chiếu URL trích từ ảnh, QR, PDF hoặc nội dung nhập trực tiếp
với **Google Safe Browsing v5**. Đây là lớp xác nhận độc lập bổ sung cho model
PhishVN: nếu Google trả về một threat match, hệ thống nâng URL lên mức nguy hiểm
và hiển thị riêng nguồn `Google Safe Browsing`; cảnh báo do các model nội bộ tạo
ra không được gắn nhãn Google.

1. Bật Safe Browsing API trong Google Cloud Console và tạo API key.
2. Điền `GOOGLE_SAFE_BROWSING_API_KEY` trong `.env`.
3. Khởi động lại backend. Nếu không có key hoặc API tạm lỗi, hệ thống vẫn dùng
   PhishVN và các lớp phân tích cục bộ như trước.

Safe Browsing API chỉ dành cho mục đích **phi thương mại**; sản phẩm thương mại
phải dùng Google Web Risk hoặc thỏa thuận phù hợp. URL được kiểm tra sẽ được gửi
tới Google. Không có kết quả khớp không đồng nghĩa URL chắc chắn an toàn. Kết quả
được cache theo thời hạn API trả về và cảnh báo URL nguy hiểm không được giữ quá
30 phút nếu chưa đối chiếu lại, theo điều khoản của Google.

Tài liệu chính thức:

- Tổng quan: https://developers.google.com/safe-browsing/
- API v5 `urls.search`: https://developers.google.com/safe-browsing/reference/rest/v5/urls/search
- Điều khoản sử dụng: https://developers.google.com/safe-browsing/terms

### Huấn luyện model ảnh không bị leakage

Model ResNet18 ảnh không được chia ngẫu nhiên từng file. Các ảnh cùng nguồn hoặc
cùng template phải nằm trong đúng một split; nếu không, ảnh biến thể của cùng một
mẫu có thể lọt vào test và làm metric tăng giả tạo.

Chuẩn bị `phishing_dataset/manifest.csv` với các cột:

```text
path,label,source,template_id,split
```

- `source`: tên nguồn/collection cụ thể (ví dụ `public_phishpedia_01`,
  `synthetic_bank_template_01`, `anonymized_user_02`), không chỉ ghi chung
  `public` hoặc `synthetic`. Một source chỉ được xuất hiện trong đúng một split.
- `template_id`: mã chung cho các ảnh cùng thiết kế/template; ảnh tự tạo từ cùng
  một template phải dùng cùng mã.
- `split`: chỉ dùng `train`, `validation`, hoặc `test`.

Huấn luyện lại đầu phân loại từ checkpoint ResNet18 cục bộ (không tải model):

```bash
python -m backend.app.ai.train_image_model \
  --dataset phishing_dataset \
  --manifest phishing_dataset/manifest.csv
```

Script thử preprocessing và regularization, chỉ fit trên train và chọn theo
`validation_macro_f1`. Script từ chối source/template đi qua nhiều split và hash
ảnh trùng giữa train/validation; không mở ảnh test để chọn model. Kết quả nằm ở
`.codex-work/image-model-upgrade/candidate.pt` và `.metrics.json`, chưa thay model đang dùng.

Tinh chỉnh thêm khối cuối của mạng và hiệu chuẩn confidence trên validation:

```bash
python -m backend.app.ai.train_image_model --finetune-only --epochs 4 \
  --checkpoint .codex-work/image-model-upgrade/candidate.pt \
  --out .codex-work/image-model-upgrade/finetuned.pt
```

Sau khi chốt model bằng validation, đánh giá một lần trên test:

```bash
python scripts/evaluate_image_holdout.py \
  --checkpoint .codex-work/image-model-upgrade/finetuned.pt \
  --out .codex-work/image-model-upgrade/holdout.json
```

Chỉ áp dụng sau khi so sánh với baseline và chạy kiểm thử pipeline/Grad-CAM.
Checkpoint chứa preprocessing và temperature để huấn luyện và suy luận dùng cùng
cấu hình. Giữ bản sao `models/phishing_resnet18.pt` trước khi thay model.

Có thể thử đầu phân loại RBF trên đặc trưng ResNet18 đã đóng băng:

```bash
python -m backend.app.ai.train_image_model --rbf-only \
  --out .codex-work/image-model-upgrade/rbf.pt
```

Đầu RBF được xuất thành phép tính Torch khả vi, nên Grad-CAM vẫn giải thích
đúng đầu ra đang dùng để phân loại. Regularization, gamma và temperature chỉ
được chọn trên validation. Không đổi ngưỡng bằng kết quả test.

Để thử bổ sung ảnh hợp lệ chưa dùng, đồng thời giữ riêng 100 ảnh đo báo nhầm:

```bash
python scripts/expand_image_training_data.py
python -m backend.app.ai.train_image_model --rbf-only \
  --manifest .codex-work/image-model-upgrade/expanded.csv \
  --out .codex-work/image-model-upgrade/rbf-expanded.pt
```

Manifest mở rộng giữ nguyên các split cũ, loại hash trùng và tách thêm theo
thư mục template. Nhóm test bổ sung chỉ có ảnh hợp lệ nên chỉ đo được báo nhầm;
script đánh giá trả riêng kết quả nhóm cũ và nhóm bổ sung bằng `--manifest`.

Thiết kế này giúp đo khả năng tổng quát hóa sang nguồn/template chưa thấy, nhưng
không đảm bảo model tự “suy nghĩ” như con người. Model chỉ có thể học các tín hiệu
đã xuất hiện trong dữ liệu; muốn kết luận ảnh mới tổng quát tốt cần test độc lập,
không dùng lại template và kiểm tra thêm false positive/false negative.
