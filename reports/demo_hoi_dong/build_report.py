from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

ROOT = Path(__file__).resolve().parent
IMAGES = ROOT / 'images'
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
sec.header_distance = sec.footer_distance = Inches(.45)
for style in doc.styles:
    if style.type in (1, 2):
        style.font.name = 'Times New Roman'
        style.font.color.rgb = RGBColor(0, 0, 0)
        rf = style.element.get_or_add_rPr().get_or_add_rFonts()
        for a in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
            rf.set(qn('w:' + a), 'Times New Roman')
        for a in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
            rf.attrib.pop(qn('w:' + a), None)
normal = doc.styles['Normal']
normal.font.size = Pt(12)
normal.paragraph_format.line_spacing = 1.1
normal.paragraph_format.space_after = Pt(6)
for name, size in [('Title', 19), ('Heading 1', 15), ('Heading 2', 13)]:
    st = doc.styles[name]
    st.font.size = Pt(size)
    st.font.bold = True
    st.paragraph_format.space_before = Pt(10)
    st.paragraph_format.space_after = Pt(6)
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'), 'nil')
doc.styles['Caption'].font.size = Pt(10)
doc.styles['Caption'].font.italic = True
doc.styles['Caption'].paragraph_format.space_after = Pt(5)

h = sec.header.paragraphs[0]
h.text = 'SCAM DETECTOR — BÁO CÁO SẢN PHẨM VÀ KỊCH BẢN DEMO'
h.runs[0].font.size = Pt(9)
p = sec.footer.paragraphs[0]
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run('Scam Detector   |   Trang ').font.size = Pt(9)
field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); p._p.append(field)

def text(s, bold=False):
    p = doc.add_paragraph()
    p.add_run(s).bold = bold
    return p

def small(s):
    p = text(s)
    for r in p.runs: r.font.size = Pt(10)
    return p

def label(a, b):
    p = doc.add_paragraph()
    p.add_run(a + ' ').bold = True
    p.add_run(b)
    return p

def page(title):
    doc.add_page_break()
    doc.add_heading(title, 1)

def step(s):
    doc.add_paragraph(s, style='List Number')

def bullet(s):
    doc.add_paragraph(s, style='List Bullet')

def table(headers, rows, widths=None, size=11):
    t = doc.add_table(rows=1, cols=len(headers))
    t.autofit = False
    if widths:
        for c, w in zip(t.columns, widths): c.width = Inches(w)
    for c, value in zip(t.rows[0].cells, headers): c.text = value
    for values in rows:
        for c, value in zip(t.add_row().cells, values): c.text = str(value)
    for ri, row in enumerate(t.rows):
        trpr = row._tr.get_or_add_trPr()
        cant = OxmlElement('w:cantSplit'); trpr.append(cant)
        if ri == 0:
            repeat = OxmlElement('w:tblHeader'); trpr.append(repeat)
        for ci, c in enumerate(row.cells):
            if widths: c.width = Inches(widths[ci])
            pr = c._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for edge in ('top', 'left', 'bottom', 'right'):
                el = OxmlElement('w:' + edge)
                for k, v in [('val','single'),('sz','4'),('color','D9D9D9')]: el.set(qn('w:'+k),v)
                borders.append(el)
            pr.append(borders)
            if ri == 0:
                shading = OxmlElement('w:shd'); shading.set(qn('w:fill'),'E8ECEB'); pr.append(shading)
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.line_spacing = 1.0
                for r in p.runs:
                    r.font.size = Pt(size)
                    if ri == 0: r.bold = True
    return t

figure_no = 0
figure_index = []
def pictures(items, width=3.06):
    global figure_no
    t = doc.add_table(rows=1, cols=len(items)); t.autofit = False
    for cell, (filename, caption) in zip(t.rows[0].cells, items):
        cell.width = Inches(6.5/len(items))
        p = cell.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        path = IMAGES / filename
        w, h = Image.open(path).size
        actual_width = min(width, 3.1 * w / h)
        run = p.add_run(); run.add_picture(str(path), width=Inches(actual_width))
        figure_no += 1
        cp = cell.add_paragraph(f'Hình {figure_no}. {caption}', style='Caption')
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        figure_index.append((str(figure_no), caption, filename))
    doc.add_paragraph().paragraph_format.space_after = Pt(0)

doc.core_properties.title = 'Scam Detector: Báo cáo sản phẩm và kịch bản demo 15–20 phút'
doc.core_properties.subject = 'Chức năng, ảnh giao diện thật, thao tác và lời thuyết trình trước hội đồng'
doc.core_properties.author = 'Nhóm thực hiện dự án Scam Detector'
doc.add_heading('BÁO CÁO DEMO SCAM DETECTOR', 0)
text('Giới thiệu sản phẩm trước hội đồng nghiên cứu khoa học', True)
text('Thời lượng chuẩn: 20 phút. Có phương án rút gọn còn 15 phút.')
text('Tài liệu dùng để tập trình bày: xác định trang cần mở, thao tác cần làm, lời dẫn cần nói và bằng chứng cần chỉ trên màn hình. Website là sản phẩm triển khai; phần nghiên cứu được giới thiệu ngắn ở cuối phần demo.')
pictures([('01_trang_chu.jpg','Trang chủ của website đang chạy tại máy dự án.')], width=3.6)
label('Phạm vi:', 'Đối chiếu mã nguồn tại D:\\scam-detector và ảnh chụp website local ngày 01/12/2026. Ảnh giữ giao diện thích ứng theo kích thước cửa sổ tại thời điểm chụp.')
label('Cách đọc:', 'Trang 2–3: danh sách chức năng. Trang 4: lịch demo. Trang 5–16: thao tác, ảnh và lời dẫn. Trang 17–18: trả lời hội đồng, chuẩn bị và phương án dự phòng. Trang 19: nguồn đối chiếu.')
small('Số lượt kiểm tra, số bản ghi và điểm trong ảnh chỉ mô tả phiên chụp. Không dùng các con số này thay cho kết quả nghiên cứu trên tập kiểm thử độc lập. Tài liệu không chứa mật khẩu đăng nhập.')

page('1. Chức năng kiểm tra nội dung')
text('Hệ thống có sáu tab nhập liệu trên giao diện tài khoản admin/SME. Ảnh và QR dùng chung một tab; âm thanh và video dùng chung một tab.')
table(['Chức năng', 'Đầu vào và xử lý', 'Kết quả cần giới thiệu'], [
('Tin nhắn','Nhập SMS, đoạn chat hoặc văn bản. Phân tích bằng mô hình văn bản và các luật ngữ cảnh.','Điểm cảnh báo, mức rủi ro, cụm từ đáng chú ý và khuyến nghị.'),
('Ảnh','Tải JPG, PNG, WEBP hoặc chụp camera. OCR, phân tích nội dung và mô hình ảnh.','Chữ trích xuất; vùng đáng chú ý; phần phân tích ảnh/Grad-CAM khi có dữ liệu.'),
('QR trong ảnh','Tìm và giải mã QR; mô tả loại nội dung chứa bên trong.','Nội dung QR và cảnh báo liên quan. Có thể tiếp tục phân tích URL được tìm thấy.'),
('Đường link','Nhập URL/tên miền. Phân tích cấu trúc tên miền, đặc trưng URL và nội dung trang nếu truy cập được.','Dấu hiệu giả mạo; báo cáo trang web; trạng thái nguồn kiểm tra và giới hạn truy cập.'),
('Tài liệu PDF','Tải PDF tối đa 15 MB; xử lý tối đa 10 trang, hỗ trợ OCR trang scan và tìm QR.','Nội dung đã đọc, bằng chứng và mức cảnh báo.'),
('Âm thanh và video','Tải bản ghi tối đa 30 MB, tối đa 3 phút. Nhận dạng lời nói; video lấy mẫu khung hình để OCR/QR.','Bản chép lời, bằng chứng theo thời gian, khung hình và khả năng phát lại khi còn file gốc.'),
('Email SME','Tải file .eml tối đa 5 MB; tab hiện với tài khoản SME hoặc admin.','Nội dung email, From, Reply-To, link và danh sách đính kèm đáng chú ý.')
], [1.12, 2.65, 2.73], size=11)
doc.add_heading('Điều kiện hoạt động', 2)
text('OCR, mô hình ảnh, mô hình lời nói và dịch vụ giải thích phụ thuộc thư viện, tài nguyên máy và cấu hình hiện tại. Google Safe Browsing và đăng nhập Google chỉ giới thiệu khi đã được cấu hình và kiểm tra hoạt động.')
text('Đánh giá video hiện tập trung vào nội dung lời nói và khung hình lấy mẫu. Không giới thiệu chức năng này là công cụ chứng thực giọng thật hoặc khuôn mặt thật.')

page('2. Chức năng người dùng, SME và quản trị')
table(['Nhóm', 'Chức năng đã có trong dự án'], [
('Kết quả kiểm tra','Hiển thị mức cảnh báo, điểm rủi ro, tóm tắt, bằng chứng, khuyến nghị và các lớp phân tích.'),
('Hỏi thêm và phản hồi','Hỏi tiếp về kết quả đang xem; gửi phản hồi kết quả đúng, cảnh báo sai hoặc bỏ sót; tài khoản có thể chấm độ hữu ích của giải thích 1–5.'),
('Xuất báo cáo','Tạo bản báo cáo để in hoặc lưu PDF bằng hộp thoại in của trình duyệt; có thể xuất từ kết quả và lịch sử.'),
('Lịch sử','Xem danh sách, tìm kiếm, lọc mức rủi ro và mở chi tiết. Khách lưu trên trình duyệt; người đăng nhập có lịch sử theo tài khoản.'),
('Thống kê','Tổng lượt phân tích, số lượt theo mức cảnh báo, xu hướng điểm rủi ro, phân bố và kết quả gần đây.'),
('Tài khoản','Đăng ký, đăng nhập, hồ sơ cá nhân, đổi mật khẩu; có tích hợp Google khi cấu hình phù hợp.'),
('Sự cố SMEs','Không gian doanh nghiệp, thành viên, tạo sự cố từ lượt kiểm tra, ưu tiên, phân công, trạng thái, ghi chú và nhật ký xác minh.'),
('Dữ liệu và mô hình','Admin thêm/theo dõi bản ghi dữ liệu huấn luyện, trạng thái kiểm chứng và thông tin phiên bản mô hình.'),
('Đánh giá','Chạy bộ đánh giá detector, xem lịch sử, theo dõi F1, Recall, cảnh báo sai; có phần nhập số liệu tham chiếu thủ công.'),
('Từ khóa và phản hồi','Quản lý cụm từ, nhóm, trọng số; xem phản hồi được lưu trong hệ thống.'),
('Thiết bị và nhật ký','Xem loại thiết bị, trình duyệt, khu vực gần đúng theo IP và các hoạt động được ghi nhận.'),
('Giao diện','Tiếng Việt/Anh, sáng/tối và bố cục thích ứng màn hình.')
], [1.5, 5.0], size=11)
small('Lưu ý khi giới thiệu: thêm bản ghi mô hình không có nghĩa là tự tải hoặc huấn luyện lại mô hình. Nhật ký và dữ liệu tham chiếu có thể bao gồm bản ghi khởi tạo phục vụ demo.')

page('3. Lịch trình demo và trang cần mở')
text('Tổng thời gian dưới đây là 20 phút, gồm thao tác và thời gian chờ. Không đọc toàn bộ tài liệu; dùng lời dẫn làm điểm tựa và chỉ trực tiếp vào kết quả.')
table(['Mốc', 'Trang/chức năng cần mở', 'Trang Word'], [
('00:00–01:00','Trang chủ; giới thiệu cách truy cập và tài khoản','5'),
('01:00–03:00','Kiểm tra → Tin nhắn; giải thích và phản hồi','6'),
('03:00–06:00','Kiểm tra → Ảnh & QR; vùng đánh dấu','7'),
('06:00–08:00','Kiểm tra → Đường link','8'),
('08:00–09:00','Kiểm tra → Tài liệu PDF','8'),
('09:00–12:00','Kiểm tra → Âm thanh & Video','9'),
('12:00–13:30','Kiểm tra → Email (SME)','10'),
('13:30–15:00','Lịch sử → Xuất PDF → Thống kê','11'),
('15:00–17:00','Sự cố SMEs → Tạo/Phân công/Xác minh','12'),
('17:00–19:00','Quản trị: chọn các trang trọng tâm','13–16'),
('19:00–20:00','Kết luận, liên hệ phần nghiên cứu','17')
], [1.2,4.55,.75])
doc.add_heading('Cách chuyển trang trên website',2)
text('Thanh điều hướng người dùng: Trang chủ, Kiểm tra, Lịch sử, Thống kê và Sự cố SMEs. Nhấn ảnh đại diện để vào hồ sơ/đăng nhập. Với admin, mở menu → Quản trị hệ thống để vào khu vực quản trị.')
text('Trên cửa sổ rộng, vị trí menu có thể khác ảnh chụp nhưng tên mục giữ nguyên. Trong khu vực quản trị, chuyển giữa Dữ liệu, Mô hình AI, Đánh giá, Từ khóa, Phản hồi, Thiết bị và Nhật ký.')
label('Chuẩn bị trước:', 'Mở sẵn các phiên tài khoản cần thiết. Không dành thời gian demo để đăng ký mới, gõ mật khẩu hoặc tải mô hình lần đầu.')

page('4. Mở đầu và giới thiệu tài khoản')
label('Thời gian:', '00:00–01:00. Mở Trang chủ; chỉ nhanh các nhóm chức năng. Trang đăng nhập chỉ giới thiệu trong vài giây nếu cần.')
pictures([('01_trang_chu.jpg','Trang chủ, nơi bắt đầu phần trình diễn.'),('10_dang_nhap.jpg','Trang đăng nhập để lưu lịch sử theo tài khoản.')])
label('Thao tác:', 'Mở website local hoặc link online đã kiểm tra trước. Nhấn Bắt đầu kiểm tra. Chuẩn bị sẵn phiên tài khoản SME/admin ở cửa sổ riêng để chuyển nhanh.')
label('Lời dẫn:', '“Kính thưa hội đồng, em xin giới thiệu Scam Detector, hệ thống hỗ trợ nhận diện dấu hiệu lừa đảo trong nội dung số. Người dùng có thể nhận cùng một thủ đoạn qua tin nhắn, ảnh, đường link hoặc cuộc gọi. Vì vậy, sản phẩm tiếp nhận nhiều loại dữ liệu và trình bày bằng chứng dẫn đến cảnh báo.”')
text('“Phần trình diễn đi theo ba vai trò: người dùng kiểm tra nội dung, doanh nghiệp phối hợp xác minh và quản trị viên theo dõi hệ thống. Người dùng khách có thể kiểm tra ngay; đăng nhập giúp lưu lịch sử theo tài khoản.”')
label('Chuyển ý:', '“Trước hết, em bắt đầu bằng một tin nhắn có yêu cầu đáng ngờ.”')

page('5. Demo tin nhắn và giải thích kết quả')
label('Thời gian:', '01:00–03:00. Mở Kiểm tra → Tin nhắn.')
pictures([('03_nhap_tin_nhan.jpg','Nhập mẫu yêu cầu mật khẩu và OTP.'),('04_ket_qua_tin_nhan.jpg','Khu vực hỏi thêm, bằng chứng và phản hồi dưới kết quả.')])
label('Mẫu nhập:', '“Tài khoản của quý khách sẽ bị khóa trong 30 phút. Vui lòng cung cấp mật khẩu và mã OTP để xác minh ngay.”')
label('Thao tác:', 'Bấm Kiểm tra ngay; chỉ mức cảnh báo, cụm từ và hướng dẫn xử lý. Cuộn tới Bằng chứng và giải thích hoặc Hỏi AI. Sau đó thử mẫu bình thường: “Chiều nay 3 giờ nhóm mình họp ở thư viện để hoàn thiện báo cáo nhé.”')
label('Lời dẫn:', '“Em đưa nguyên nội dung tin nhắn vào hệ thống. Kết quả cho biết mức cảnh báo và những dấu hiệu được phát hiện, chẳng hạn yêu cầu thông tin truy cập hoặc gây áp lực thời gian. Người dùng có thể đọc lý do trước khi quyết định làm theo.”')
text('“Em kiểm tra thêm một tin nhắn sinh hoạt bình thường để đối chiếu. Đây là hai ví dụ minh họa, không thay cho việc đánh giá trên một tập dữ liệu kiểm thử.”')
small('Phiên chụp đã trả điểm 90/100 cho mẫu đáng ngờ. Khi demo, đọc kết quả hiện tại; không cam kết điểm số cố định hoặc gọi điểm rủi ro là xác suất lừa đảo.')

page('6. Demo ảnh, OCR và mã QR')
label('Thời gian:', '03:00–06:00. Mở Kiểm tra → Ảnh & QR.')
pictures([('23_ket_qua_anh.jpg','Tóm tắt phân tích ảnh kiểm thử giả mạo ngân hàng.'),('24_vung_anh_danh_dau.jpg','Các vùng chữ đáng chú ý được đánh dấu trên ảnh.')])
label('Thao tác:', 'Tải ảnh 04_sms_mao_danh_vietcombank.png trong tests/fixtures/images/lua_dao_scam. Bấm Kiểm tra ngay. Mở chữ OCR, chỉ vùng đánh dấu và giải thích. Sau đó tải một ảnh QR đã thử trước để xem nội dung giải mã.')
label('Lời dẫn:', '“Người dùng thường có ảnh chụp màn hình và không tiện nhập lại văn bản. Hệ thống đọc chữ trong ảnh và chỉ ra vị trí cần chú ý. Em đối chiếu phần chữ được nhận dạng với ảnh gốc, rồi xem bằng chứng và khuyến nghị.”')
text('“Với QR, hệ thống trình bày nội dung chứa bên trong để người dùng kiểm tra trước khi mở liên kết hoặc tiếp tục thao tác.”')
label('Nếu mở phân tích ảnh:', 'Giới thiệu Grad-CAM là vùng có ảnh hưởng tới dự đoán của mô hình ảnh khi dữ liệu này sẵn có; không gọi đây là bằng chứng xác thực ảnh giả.')
small('Ảnh trong báo cáo là kết quả thật của một mẫu kiểm thử trong dự án, không phải kết luận về một giao dịch thực tế. Chất lượng OCR và mô hình có thể ảnh hưởng kết quả.')

page('7. Demo đường link và tài liệu PDF')
label('Thời gian:', '06:00–08:00 cho URL; 08:00–09:00 cho PDF.')
pictures([('05_duong_link.jpg','Kiểm tra → Đường link, nhập URL hoặc tên miền.'),('06_tai_lieu_pdf.jpg','Kiểm tra → Tài liệu, chọn PDF cần phân tích.')])
label('Thao tác URL:', 'Nhập URL đã chạy thử; bấm Kiểm tra ngay. Chỉ tên miền, dấu hiệu giả mạo, trạng thái truy cập và phần nội dung trang được đọc. Nếu nguồn đối chiếu chưa hoạt động, nói rõ trạng thái đó.')
label('Lời dẫn URL:', '“Tên hiển thị quen thuộc chưa đủ để tin một đường link. Hệ thống xem xét địa chỉ, cấu trúc tên miền và nội dung trang nếu truy cập được. Những dấu hiệu này được trình bày để người dùng hiểu vì sao cần xác minh.”')
label('Thao tác PDF:', 'Tải PDF ngắn 1–2 trang đã thử trước. Chỉ văn bản trích xuất, QR nếu có và kết quả phân tích.')
label('Lời dẫn PDF:', '“Thông tin đáng ngờ cũng có thể xuất hiện trong thông báo hoặc hóa đơn PDF. Hệ thống đọc nội dung trực tiếp, hỗ trợ OCR trang dạng ảnh và tìm QR; phiên bản hiện tại xử lý tối đa 10 trang.”')
small('Không giới thiệu URL “an toàn tuyệt đối” khi không có kết quả khớp từ danh sách đe dọa hoặc khi chưa đọc đủ nội dung trang. PDF trong phiên chụp là màn hình nhập liệu, không phải một lượt đánh giá tài liệu đã hoàn tất.')

page('8. Demo âm thanh và video')
label('Thời gian:', '09:00–12:00. Mở Kiểm tra → Âm thanh & Video.')
pictures([('07_am_thanh_video.jpg','Màn hình tải bản ghi, tối đa 30 MB và 3 phút.'),('25_bao_cao_am_thanh.jpg','Báo cáo âm thanh đã lưu, có bằng chứng theo mốc thời gian.')])
label('Thao tác:', 'Tải bản ghi ngắn 20–40 giây đã thử trước. Xem bản chép lời, chọn bằng chứng và bấm mốc thời gian để nghe lại khi file còn trong phiên. Với video, chỉ khung hình được lấy mẫu và dấu hiệu đọc được.')
label('Lời dẫn:', '“Hệ thống nhận dạng lời nói và tìm các yêu cầu đáng chú ý trong phần nội dung đã đọc. Mỗi bằng chứng được gắn với mốc thời gian để đối chiếu lại bản ghi. Video được xem xét thêm ở các khung hình lấy mẫu, gồm chữ và QR trên màn hình.”')
text('“Đây là phân tích nội dung, chưa phải giám định giọng nói giả hoặc khuôn mặt deepfake. Nếu nhận dạng lời nói chưa đầy đủ, em đọc giới hạn đó cùng kết quả.”')
small('Hình bên phải mở từ lịch sử file 04_canh_bao_phong_tranh.wav, là nội dung cảnh báo phòng tránh, điểm 20/100 trong bản lưu. Không gọi đây là cuộc gọi lừa đảo đã được xác minh. Trong lịch sử, file gốc không được lưu nên nút phát lại có thể bị vô hiệu hóa. Muốn demo nghe lại, cần tải file ngay trong phiên.')

page('9. Demo email dành cho SME')
label('Thời gian:', '12:00–13:30. Dùng tài khoản SME hoặc admin → Kiểm tra → Email (SME).')
pictures([('11_email_sme.jpg','Tab Email (SME), tiếp nhận file .eml tối đa 5 MB.')],width=3.2)
label('Thao tác:', 'Chọn file email .eml đã chuẩn bị; bấm Kiểm tra ngay. Khi có kết quả, chỉ tiêu đề, From, Reply-To, nội dung, link và tên/loại tệp đính kèm. Không dùng file .msg vì phiên bản hiện tại chưa hỗ trợ.')
label('Lời dẫn:', '“Đối với doanh nghiệp, email yêu cầu thanh toán hoặc thay đổi thông tin nhận tiền cần được xác minh cẩn thận. Chức năng này đọc file email và trình bày các dấu hiệu liên quan đến nội dung và người gửi.”')
text('“Ví dụ, Reply-To khác miền người gửi là một điểm cần xem xét. Hệ thống cũng chỉ ra đính kèm thực thi hoặc hỗ trợ macro, giúp người dùng biết nội dung nào cần kiểm tra trước.”')
label('Phạm vi cần nói đúng:', 'File .eml có thể bị sửa header. Hệ thống chưa xác minh SPF/DKIM/DMARC, chưa mở hoặc quét mã độc bên trong tệp đính kèm. Không giới thiệu là đã chứng thực người gửi hoặc email sạch virus.')
label('Chuyển ý:', '“Sau khi có kết quả, người dùng có thể lưu lại, xuất báo cáo hoặc chuyển sang quy trình xác minh của doanh nghiệp.”')

page('10. Lịch sử, xuất báo cáo và thống kê')
label('Thời gian:', '13:30–15:00. Mở Lịch sử, sau đó Thống kê.')
pictures([('08_lich_su.jpg','Lịch sử của chế độ khách, lưu tại trình duyệt.'),('09_thong_ke.jpg','Thống kê theo lịch sử của tài khoản tại phiên chụp.')])
label('Thao tác:', 'Tìm một lượt kiểm tra, lọc mức rủi ro, bấm Mở phân tích. Bấm Xuất PDF để mở hộp thoại in/lưu PDF, rồi đóng hộp thoại. Chuyển sang Thống kê để xem xu hướng và phân bố.')
label('Lời dẫn:', '“Người dùng có thể tìm lại kết quả và xem bằng chứng mà không nhập lại nội dung. Kết quả được xuất thành báo cáo để lưu hoặc trao đổi trong quá trình xác minh. Với khách, lịch sử nằm trên trình duyệt; với tài khoản, lịch sử được lưu theo người dùng.”')
text('“Trang thống kê tổng hợp số lượt kiểm tra và phân bố mức cảnh báo. Các biểu đồ mô tả hoạt động sử dụng, không thể hiện độ chính xác của thuật toán.”')
label('Phản hồi:', 'Ở trang kết quả, giới thiệu ba lựa chọn Kết quả đúng, Cảnh báo sai, Bỏ sót lừa đảo; có thể gửi ghi chú. Phần đánh giá độ hữu ích của giải thích dùng thang 1–5 cho tài khoản có lượt kiểm tra đã lưu.')

page('11. Quản lý sự cố doanh nghiệp SME')
label('Thời gian:', '15:00–17:00. Mở Sự cố SMEs, chọn không gian doanh nghiệp.')
pictures([('12_su_co_sme.jpg','Chọn doanh nghiệp và quản lý thành viên.'),('21_chi_tiet_su_co.jpg','Các trường phân công, ghi chú và cập nhật sự cố.')])
label('Thao tác:', 'Chọn lượt kiểm tra đã lưu, đặt tiêu đề “Xác minh email yêu cầu thanh toán”, chọn ưu tiên và tạo sự cố. Mở sự cố, phân công thành viên, chuyển Đang xác minh, nhập ghi chú và lưu. Nếu đóng sự cố, ghi kết quả xác minh.')
label('Lời dẫn:', '“Một cảnh báo trong doanh nghiệp thường cần nhiều người phối hợp. Em chuyển kết quả kiểm tra thành sự cố để gắn bằng chứng, mức ưu tiên và người phụ trách. Các thành viên có thể theo dõi trạng thái và quá trình xác minh.”')
text('“Hệ thống hỗ trợ bốn trạng thái: Mới, Đang xác minh, Đã xử lý và Cảnh báo sai. Nhật ký giúp xem lại cập nhật và ghi chú trong quá trình xử lý.”')
small('Ảnh chụp minh họa không gian và một sự cố đã có, không khẳng định có sự cố thật hoặc đã hoàn tất xác minh. Khi tạo sự cố, bằng chứng của lượt kiểm tra được chia sẻ với thành viên doanh nghiệp; dùng dữ liệu demo đã chuẩn bị.')

page('12. Quản trị dữ liệu và thông tin mô hình')
label('Thời gian:', 'Nằm trong khoảng 17:00–19:00. Mở menu → Quản trị hệ thống. Ưu tiên 20–30 giây cho hai trang này.')
pictures([('14_admin_du_lieu.jpg','Quản trị → Dữ liệu huấn luyện.'),('15_admin_mo_hinh.jpg','Quản trị → Mô hình AI.')])
label('Thao tác:', 'Ở Dữ liệu, chỉ danh mục và trạng thái kiểm chứng. Ở Mô hình AI, chỉ tên phiên bản, mô tả và trạng thái được ghi nhận.')
label('Lời dẫn:', '“Khu vực quản trị theo dõi bản ghi dữ liệu phục vụ nghiên cứu, bao gồm danh mục và trạng thái kiểm chứng. Trang mô hình lưu thông tin phiên bản để thuận tiện theo dõi và liên hệ với các bản ghi đánh giá.”')
label('Diễn đạt chính xác:', 'Các bảng này có dữ liệu khởi tạo trong script seed_admin_data.py. Số bản ghi trên dashboard không đại diện toàn bộ dữ liệu huấn luyện trên đĩa. Thêm thông tin mô hình tại đây không tự huấn luyện, tải checkpoint hoặc chứng minh mô hình đó đang được pipeline suy luận sử dụng.')
label('Điểm cần chỉ:', 'Tách việc quản lý thông tin phục vụ nghiên cứu với việc chạy mô hình thực tế; khi được hỏi mô hình đang dùng, đối chiếu cấu hình runtime và mã xử lý.')

page('13. Quản trị đánh giá và từ khóa')
label('Thời gian:', 'Nằm trong khoảng 17:00–19:00. Đây là hai trang quản trị nên ưu tiên trình bày.')
pictures([('16_admin_danh_gia.jpg','Quản trị → Đánh giá, có nút chạy bộ kiểm thử.'),('17_admin_tu_khoa.jpg','Quản trị → Từ khóa, nhóm và trọng số.')])
label('Thao tác:', 'Mở Đánh giá, chỉ nút Chạy đánh giá tự động và lịch sử. Không chạy trực tiếp nếu chưa đo thời gian. Chuyển Từ khóa, chỉ một cụm từ, nhóm và trọng số; không cần thêm quy tắc trong buổi trình diễn.')
label('Lời dẫn:', '“Ngoài phần giao diện, hệ thống có công cụ chạy bộ ca kiểm thử bằng pipeline phân tích. Các chỉ số được xem đồng thời để quan sát khả năng phát hiện và cảnh báo nhầm. Phần từ khóa cho phép bổ sung các cụm từ đã kiểm chứng.”')
label('Lưu ý về số liệu:', 'Ảnh có số liệu lịch sử đã lưu, gồm giá trị 100%. Không đọc thành độ chính xác 100% ngoài thực tế. Script khởi tạo có cả kết quả benchmark, bản tham chiếu dựng sẵn và điểm hữu ích được gán sẵn. Muốn báo cáo khoa học phải xác định bộ mẫu, cỡ mẫu, nguồn nhãn và cách đo từng chỉ số.')

page('14. Quản trị phản hồi và nhật ký')
label('Thời gian:', 'Giới thiệu nhanh trong phần quản trị; có thể bỏ qua thao tác mở nếu gần hết thời gian.')
pictures([('18_admin_phan_hoi.jpg','Quản trị → Phản hồi người dùng.'),('19_admin_nhat_ky.jpg','Quản trị → Nhật ký hệ thống.')])
label('Thao tác:', 'Mở Phản hồi để xem các trường hợp người dùng xác nhận đúng, cảnh báo sai hoặc bỏ sót. Mở Nhật ký để giới thiệu loại hoạt động, nội dung và thời gian được lưu.')
label('Lời dẫn:', '“Phản hồi giúp nhóm tìm những trường hợp cần xem lại, đặc biệt là cảnh báo sai và bỏ sót. Những phản hồi này là thông tin đầu vào để kiểm định, chưa tự trở thành nhãn chuẩn hoặc tự làm mô hình học lại.”')
text('“Trang nhật ký cho phép xem lại các hoạt động được ghi nhận trong hệ thống, phục vụ theo dõi và quản trị.”')
small('Một phần phản hồi và nhật ký được tạo bởi script khởi tạo dữ liệu. Khi sử dụng trong báo cáo khoa học, phải tách dữ liệu minh họa khỏi phản hồi thu thập trong nghiên cứu người dùng. Không dùng các dòng nhật ký dựng sẵn để chứng minh sự kiện thực tế đã xảy ra.')

page('15. Thiết bị, hồ sơ và tùy chọn hiển thị')
label('Thời gian:', 'Giới thiệu bằng một câu hoặc giữ làm phần dự phòng khi hội đồng hỏi thêm.')
pictures([('20_admin_thiet_bi.jpg','Quản trị → Thiết bị, ảnh cắt phần tổng quan.'),('22_ho_so.jpg','Tài khoản của bạn, hồ sơ và thống kê tài khoản.')])
label('Lời dẫn thiết bị:', '“Hệ thống ghi nhận loại thiết bị, trình duyệt và khu vực mạng gần đúng để phục vụ quản trị truy cập. Vị trí theo IP không phải vị trí GPS hay công cụ xác định danh tính.”')
label('Lời dẫn hồ sơ:', '“Người dùng có thể xem hồ sơ, chỉnh sửa thông tin và đổi mật khẩu. Giao diện hỗ trợ tiếng Việt, tiếng Anh, sáng/tối và bố cục theo kích thước thiết bị.”')
label('Thao tác cần thiết:', 'Chỉ mở trang và chỉ trường thông tin. Không cần đổi mật khẩu, cập nhật hồ sơ hoặc cấp quyền camera trong buổi demo.')
small('Ảnh thiết bị chỉ lấy phần tổng quan, không đưa danh sách IP truy cập vào tài liệu trình diễn. Số lượng hiển thị có thể bao gồm thiết bị thử nghiệm và dữ liệu khởi tạo. Không sử dụng các số này để kết luận về quy mô người dùng thật.')

page('16. Kết thúc và liên hệ phần nghiên cứu')
label('Thời gian:', '19:00–20:00. Quay về Trang chủ hoặc kết quả ảnh có bằng chứng rõ nhất.')
label('Lời kết:', '“Qua phần trình diễn, sản phẩm hỗ trợ kiểm tra nhiều dạng nội dung, giải thích dấu hiệu tìm được, lưu và xuất kết quả. Với doanh nghiệp, kết quả có thể chuyển thành sự cố để phân công và theo dõi xác minh.”')
text('“Phần nghiên cứu tập trung vào phương pháp phát hiện và kết hợp bằng chứng. Phần mềm là môi trường triển khai và thực nghiệm phương pháp đó. Hệ thống hỗ trợ nhận diện rủi ro; kết quả cần được đối chiếu với thông tin xác minh thực tế. Em xin kết thúc phần trình diễn sản phẩm.”')
doc.add_heading('Nếu hội đồng hỏi: nghiên cứu thuật toán gì?',2)
text('“Trong dự án có TF-IDF kết hợp Linear SVM cho phân loại văn bản, Logistic Regression cho phân loại dạng lừa đảo, Histogram Gradient Boosting cho đặc trưng URL và mô hình ResNet18 cho ảnh. Hệ thống kết hợp kết quả với luật ngữ cảnh để đưa ra cảnh báo và bằng chứng. Đóng góp nghiên cứu cần được đánh giá bằng so sánh từng thành phần với phương pháp kết hợp trên tập kiểm thử tách biệt.”')
table(['Câu hỏi', 'Cách trả lời sát phạm vi'],[
('Có chính xác tuyệt đối không?','Không. Có thể cảnh báo sai hoặc bỏ sót; báo cáo chỉ số trên tập kiểm thử cụ thể, không suy rộng từ vài mẫu demo.'),
('Vì sao mẫu bình thường có từ OTP?','Cần xét ngữ cảnh: cảnh báo phòng tránh khác yêu cầu cung cấp OTP. Đây là nhóm mẫu cần kiểm tra riêng khi đánh giá.'),
('Có phát hiện deepfake không?','Phần âm thanh/video hiện chưa kiểm định sinh trắc học giọng hoặc khuôn mặt; chủ yếu phân tích nội dung đọc được.'),
('Có tự học khi nhận phản hồi không?','Phản hồi được lưu để xem xét; chưa có cơ sở nói hệ thống tự huấn luyện lại ngay từ phản hồi.'),
('Có cần Internet không?','Website local vẫn cần backend đang chạy. Mô hình và dịch vụ có thể chạy local hoặc cần mạng tùy cấu hình; link online cần kết nối mạng.')
],[1.75,4.75],size=11)

page('17. Chuẩn bị và phương án demo 15 phút')
doc.add_heading('Danh sách chuẩn bị trước buổi báo cáo',2)
for s in [
'Khởi động hệ thống trước, kiểm tra một lượt tin nhắn và một lượt ảnh để mô hình được nạp. Giữ máy thức và nguồn điện ổn định.',
'Mở sẵn website local và kiểm tra link online. Có phiên đăng nhập SME/admin riêng; không đưa mật khẩu lên máy chiếu hoặc vào báo cáo.',
'Chuẩn bị hai tin nhắn, ảnh rõ chữ, ảnh QR, URL đã thử, PDF ngắn, bản ghi 20–40 giây, video ngắn và email .eml.',
'Chuẩn bị một doanh nghiệp có thành viên và một lượt kiểm tra đã lưu để tạo sự cố. Dùng dữ liệu minh họa không chứa thông tin riêng.',
'Đo thời gian từng mẫu. Với video hoặc mô hình tải chậm, mở kết quả đã chạy trước và nói rõ đó là kết quả có sẵn.',
'Quay một video dự phòng và lưu ảnh kết quả. Khi có lỗi mạng, chuyển sang local hoặc video đã quay; không xin link mới liên tục.',
]: bullet(s)
doc.add_heading('Rút gọn còn 15 phút',2)
table(['Khoảng', 'Nội dung giữ lại'],[
('00:00–01:00','Trang chủ và mục tiêu sản phẩm.'),
('01:00–03:00','Hai mẫu tin nhắn; chỉ bằng chứng và khuyến nghị.'),
('03:00–05:30','Ảnh và QR; tập trung OCR/vùng đáng chú ý.'),
('05:30–07:00','URL; PDF chỉ mở màn hình hoặc kết quả đã có.'),
('07:00–09:30','Một bản ghi; video dùng kết quả đã chạy trước.'),
('09:30–10:30','Email SME và giới hạn xác minh.'),
('10:30–11:30','Lịch sử, xuất PDF và thống kê.'),
('11:30–13:30','Một luồng sự cố doanh nghiệp.'),
('13:30–14:30','Quản trị: Đánh giá và Từ khóa.'),
('14:30–15:00','Kết luận sản phẩm và phần nghiên cứu.')
],[1.25,5.25],size=10.5)
small('Câu dùng khi có lỗi: “Nguồn này chưa sẵn sàng trong phiên hiện tại; em chuyển sang kết quả đã phân tích trước để trình bày cấu trúc báo cáo và giới hạn xử lý.” Không gọi kết quả lưu sẵn là lượt chạy trực tiếp.')

page('18. Nguồn đối chiếu và danh mục ảnh')
text('Tài liệu là báo cáo sản phẩm và hướng dẫn trình diễn, không phải báo cáo thực nghiệm khoa học hoàn chỉnh. Chức năng được đối chiếu với các tệp trong dự án và ảnh chụp từ http://127.0.0.1:8000/.')
table(['Nội dung', 'Tệp mã nguồn đối chiếu trong D:\\scam-detector'],[
('Trang và vai trò','frontend-react/src/App.jsx; components/Navbar.jsx; pages/Scan/ScanPage.jsx'),
('Kết quả, hỏi thêm','pages/Scan/ScanPage.jsx; backend/app/api/routers/scans.py'),
('Ảnh, URL và PDF','backend/app/services/analysis.py; services/url_analysis.py; document/pdf_service.py'),
('Âm thanh/video/email','backend/app/services/media_analysis.py; video_analysis.py; email_analysis.py'),
('Lịch sử và xuất PDF','frontend-react/src/pages/History/HistoryPage.jsx; utils/reportExport.js'),
('Doanh nghiệp','frontend-react/src/pages/Incidents/IncidentsPage.jsx; backend/app/api/routers/incidents.py'),
('Quản trị và số liệu','frontend-react/src/pages/Admin/AdminPage.jsx; backend/app/api/routers/admin.py; scripts/seed_admin_data.py'),
('Mô hình nghiên cứu','backend/app/ai/train_vn_text_model.py; phishvn_url_model.py; phishing_model.py')
],[1.45,5.05],size=10)
doc.add_heading('Danh mục ảnh theo trang của báo cáo',2)
table(['Trang Word', 'Màn hình và số hình'],[
('1, 5','Trang chủ (Hình 1–2); Đăng nhập (Hình 3).'),
('6','Nhập tin nhắn và vùng hỏi thêm/phản hồi (Hình 4–5).'),
('7','Tóm tắt kết quả ảnh; vùng đánh dấu (Hình 6–7).'),
('8','Nhập URL và PDF (Hình 8–9).'),
('9','Tải âm thanh/video; báo cáo âm thanh lưu sẵn (Hình 10–11).'),
('10','Email SME (Hình 12).'),
('11','Lịch sử khách; thống kê tài khoản (Hình 13–14).'),
('12','Không gian SME; biểu mẫu xử lý sự cố (Hình 15–16).'),
('13–14','Dữ liệu; mô hình; đánh giá; từ khóa (Hình 17–20).'),
('15–16','Phản hồi; nhật ký; thiết bị; hồ sơ (Hình 21–24).')
],[1.0,5.5],size=10)
small('Các ảnh được nhúng trực tiếp trong Word và có chú thích; không cần kết nối Internet để xem ảnh. Hình thiết bị được cắt phần tổng quan. Các màn hình nhập liệu không được trình bày như bằng chứng chức năng đã hoàn tất phân tích.')

target = ROOT / 'Bao_cao_demo_Scam_Detector.docx'
doc.save(target)
print(f'Created {target}; {figure_no} embedded figures; {len(doc.paragraphs)} paragraphs')
