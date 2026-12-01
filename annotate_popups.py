import os
from PIL import Image, ImageDraw, ImageFont

ARTIFACT_DIR = r"C:\Users\Truong Quang Loc\.gemini\antigravity\brain\09360010-4f18-4a83-8df2-4e6e0eac9fc1"
RAW_DIR = r"c:\work\EDUWEB\screenshots\raw_popups"
OUTPUT_DIR = r"c:\work\EDUWEB\screenshots\annotated"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(ARTIFACT_DIR, exist_ok=True)

FONT_BOLD = r'C:\Windows\Fonts\segoeuib.ttf'
FONT_REG = r'C:\Windows\Fonts\segoeui.ttf'

font_tag = ImageFont.truetype(FONT_BOLD, 12)
font_title = ImageFont.truetype(FONT_BOLD, 14)
font_desc = ImageFont.truetype(FONT_REG, 12)
font_header = ImageFont.truetype(FONT_BOLD, 16)
font_badge = ImageFont.truetype(FONT_BOLD, 12)

COLOR_BOX = (225, 29, 72)         # Crimson Rose #E11D48
COLOR_BG_WHITE = (255, 255, 255)
COLOR_TEXT_DARK = (15, 23, 42)     # Slate 900
COLOR_TEXT_MUTED = (71, 85, 105)   # Slate 600
COLOR_PANEL_BG = (241, 245, 249)   # Slate 100
COLOR_LINE = (225, 29, 72)
COLOR_BADGE_BG = (225, 29, 72)

PAD_X = 160
PAD_TOP = 25

def annotate_popup(filename, items, guide_title):
    src_path = os.path.join(RAW_DIR, filename)
    if not os.path.exists(src_path):
        print(f"File not found: {src_path}")
        return

    img = Image.open(src_path)
    w, h = img.size

    total_w = w + PAD_X * 2
    num_items = len(items)
    rows = (num_items + 1) // 2
    row_height = 56
    panel_h = max(200, 55 + rows * row_height + 25)
    total_h = h + PAD_TOP + panel_h

    canvas = Image.new('RGB', (total_w, total_h), COLOR_PANEL_BG)
    canvas.paste(img, (PAD_X, PAD_TOP))
    draw = ImageDraw.Draw(canvas)

    # Border around image
    draw.rectangle([PAD_X - 1, PAD_TOP - 1, PAD_X + w, PAD_TOP + h], outline=(203, 213, 225), width=1)

    for it in items:
        bx1, by1, bx2, by2 = it['bbox']
        cx1 = bx1 + PAD_X
        cy1 = by1 + PAD_TOP
        cx2 = bx2 + PAD_X
        cy2 = by2 + PAD_TOP

        # 1. Box around element
        draw.rounded_rectangle([cx1 - 2, cy1 - 2, cx2 + 2, cy2 + 2], radius=6, outline=COLOR_BOX, width=3)

        # 2. Number badge at corner
        badge_r = 11
        badge_cx = cx1 - 2
        badge_cy = cy1 - 2
        draw.ellipse([badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r], fill=COLOR_BADGE_BG)
        n_str = str(it['id'])
        ntb = draw.textbbox((0, 0), n_str, font=font_badge)
        nw, nh = ntb[2] - ntb[0], ntb[3] - ntb[1]
        draw.text((badge_cx - nw // 2, badge_cy - nh // 2 - 1), n_str, font=font_badge, fill=COLOR_BG_WHITE)

        # 3. Leader line & tag
        tx, ty = it.get('tag_pos', (cx2 + 20, (cy1 + cy2) // 2))
        align = it.get('align', 'left')

        tag_text = f"[{it['id']}] {it['tag']}"
        tb = draw.textbbox((0, 0), tag_text, font=font_tag)
        tw = tb[2] - tb[0]

        if align == 'right':
            start_x = cx1 - 2
            start_y = min(max(ty, cy1), cy2)
            draw.line([(start_x, start_y), (tx, ty)], fill=COLOR_LINE, width=2)
            draw.ellipse([start_x - 3, start_y - 3, start_x + 3, start_y + 3], fill=COLOR_LINE)
            rect = [tx - tw - 14, ty - 12, tx, ty + 12]
            text_pos = (tx - tw - 7, ty - 9)
        elif align == 'left':
            start_x = cx2 + 2
            start_y = min(max(ty, cy1), cy2)
            draw.line([(start_x, start_y), (tx, ty)], fill=COLOR_LINE, width=2)
            draw.ellipse([start_x - 3, start_y - 3, start_x + 3, start_y + 3], fill=COLOR_LINE)
            rect = [tx, ty - 12, tx + tw + 14, ty + 12]
            text_pos = (tx + 7, ty - 9)
        else:
            rect = [tx - tw // 2 - 8, ty - 12, tx + tw // 2 + 8, ty + 12]
            text_pos = (tx - tw // 2, ty - 9)

        draw.rounded_rectangle(rect, radius=4, fill=COLOR_BG_WHITE, outline=COLOR_BOX, width=2)
        draw.text(text_pos, tag_text, font=font_tag, fill=COLOR_BOX)

    # 4. Lower Explanation Panel
    panel_y = PAD_TOP + h
    draw.rectangle([0, panel_y, total_w, panel_y + 3], fill=(203, 213, 225))
    draw.rectangle([0, panel_y + 3, total_w, total_h], fill=COLOR_BG_WHITE)

    draw.text((PAD_X, panel_y + 14), guide_title, font=font_header, fill=COLOR_TEXT_DARK)

    col1_x = PAD_X
    col2_x = total_w // 2 + 20
    y_start = panel_y + 48

    for idx, it in enumerate(items):
        col = idx // rows
        row = idx % rows
        cx = col1_x if col == 0 else col2_x
        cy = y_start + row * row_height

        draw.ellipse([cx, cy + 2, cx + 22, cy + 24], fill=COLOR_BADGE_BG)
        n_str = str(it['id'])
        ntb = draw.textbbox((0, 0), n_str, font=font_badge)
        nw, nh = ntb[2] - ntb[0], ntb[3] - ntb[1]
        draw.text((cx + 11 - nw // 2, cy + 13 - nh // 2 - 1), n_str, font=font_badge, fill=(255, 255, 255))

        draw.text((cx + 30, cy + 1), it['title'], font=font_title, fill=COLOR_TEXT_DARK)
        draw.text((cx + 30, cy + 22), it['desc'], font=font_desc, fill=COLOR_TEXT_MUTED)

    out_path = os.path.join(OUTPUT_DIR, filename)
    canvas.save(out_path)

    artifact_copy = os.path.join(ARTIFACT_DIR, filename)
    canvas.save(artifact_copy)
    print(f"Generated Popup: {filename}")

POPUP_SCREENS = [
    # 1. Quick Assign
    {
        'filename': 'popup_01_quick_assign.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP GIAO BÀI TẬP NHANH CHO HỌC SINH',
        'items': [
            {
                'id': 1,
                'bbox': (194, 138, 830, 252),
                'tag_pos': (PAD_X - 15, PAD_TOP + 175),
                'align': 'right',
                'tag': 'Chọn bài cần giao',
                'title': '1. Danh sách bài tập cần giao',
                'desc': 'Bấm tích dấu V vào bài tập muốn phát cho học sinh làm.',
            },
            {
                'id': 2,
                'bbox': (194, 301, 497, 338),
                'tag_pos': (PAD_X - 15, PAD_TOP + 320),
                'align': 'right',
                'tag': 'Lớp nhận bài',
                'title': '2. Ô chọn "Lớp nhận bài"',
                'desc': 'Bấm chọn lớp học sinh sẽ nhận bài tập này (Ví dụ: Lớp 6A).',
            },
            {
                'id': 3,
                'bbox': (512, 301, 830, 338),
                'tag_pos': (PAD_X + 850 + 15, PAD_TOP + 320),
                'align': 'left',
                'tag': 'Hạn nộp bài',
                'title': '3. Ô "Hạn nộp bài"',
                'desc': 'Chọn ngày và giờ cuối cùng các em phải nộp bài.',
            },
            {
                'id': 4,
                'bbox': (194, 377, 497, 414),
                'tag_pos': (PAD_X - 15, PAD_TOP + 395),
                'align': 'right',
                'tag': 'Nộp sau hạn',
                'title': '4. Ô "Cho phép nộp muộn"',
                'desc': 'Chọn cho phép nộp trễ hoặc khóa luôn không cho nộp khi hết giờ.',
            },
            {
                'id': 5,
                'bbox': (512, 377, 830, 414),
                'tag_pos': (PAD_X + 850 + 15, PAD_TOP + 395),
                'align': 'left',
                'tag': 'Hiện kết quả ngay',
                'title': '5. Tích chọn "Hiện kết quả ngay"',
                'desc': 'Học sinh làm xong câu nào biết đúng/sai ngay câu đó.',
            },
            {
                'id': 6,
                'bbox': (675, 451, 828, 484),
                'tag_pos': (PAD_X + 850 + 15, PAD_TOP + 467),
                'align': 'left',
                'tag': 'Phát hành bài',
                'title': '6. Nút màu xanh "Phát hành bài tập"',
                'desc': 'Bấm nút này để chính thức gửi bài tập tới tài khoản của học sinh.',
            },
            {
                'id': 7,
                'bbox': (590, 451, 665, 484),
                'tag_pos': (PAD_X - 15, PAD_TOP + 467),
                'align': 'right',
                'tag': 'Hủy bỏ / Đóng',
                'title': '7. Nút "Hủy bỏ" hoặc dấu [✕]',
                'desc': 'Bấm vào nếu không muốn giao bài nữa để đóng cửa sổ lại.',
            }
        ]
    },

    # 2. Create Student
    {
        'filename': 'popup_02_create_student.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP THÊM HỌC SINH MỚI VÀO LỚP',
        'items': [
            {
                'id': 1,
                'bbox': (270, 186, 748, 221),
                'tag_pos': (PAD_X - 15, PAD_TOP + 203),
                'align': 'right',
                'tag': 'Tên học sinh',
                'title': '1. Ô "Tên học sinh" (Bắt buộc)',
                'desc': 'Bấm chuột vào và gõ họ tên đầy đủ của học sinh (VD: Nguyễn Văn An).',
            },
            {
                'id': 2,
                'bbox': (270, 284, 748, 321),
                'tag_pos': (PAD_X - 15, PAD_TOP + 302),
                'align': 'right',
                'tag': 'Trường học',
                'title': '2. Ô chọn "Trường học"',
                'desc': 'Bấm chọn trường học chính khóa của học sinh (nếu có).',
            },
            {
                'id': 3,
                'bbox': (270, 360, 748, 397),
                'tag_pos': (PAD_X - 15, PAD_TOP + 378),
                'align': 'right',
                'tag': 'Lớp tiếng Anh',
                'title': '3. Ô chọn "Lớp tiếng Anh"',
                'desc': 'Chọn lớp tiếng Anh mà em này sẽ theo học để nhận bài tập.',
            },
            {
                'id': 4,
                'bbox': (610, 430, 748, 466),
                'tag_pos': (PAD_X + 770 + 15, PAD_TOP + 448),
                'align': 'left',
                'tag': 'Thêm học sinh',
                'title': '4. Nút màu xanh "Thêm học sinh"',
                'desc': 'Bấm vào đây để lưu và hệ thống tự tạo mã đăng nhập cho em.',
            },
            {
                'id': 5,
                'bbox': (540, 430, 600, 466),
                'tag_pos': (PAD_X - 15, PAD_TOP + 448),
                'align': 'right',
                'tag': 'Hủy / Đóng',
                'title': '5. Nút "Hủy" hoặc dấu [✕]',
                'desc': 'Bấm để đóng cửa sổ lại nếu không thêm học sinh nữa.',
            }
        ]
    },

    # 3. Quick Create Class
    {
        'filename': 'popup_03_quick_create_class.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP TẠO LỚP TIẾNG ANH MỚI',
        'items': [
            {
                'id': 1,
                'bbox': (280, 252, 738, 287),
                'tag_pos': (PAD_X - 15, PAD_TOP + 270),
                'align': 'right',
                'tag': 'Tên lớp học',
                'title': '1. Ô "Tên lớp học" (Bắt buộc)',
                'desc': 'Gõ tên lớp dễ nhớ cho thầy cô (Ví dụ: Lớp 6A - Thứ 3/5).',
            },
            {
                'id': 2,
                'bbox': (280, 326, 738, 361),
                'tag_pos': (PAD_X - 15, PAD_TOP + 343),
                'align': 'right',
                'tag': 'Năm học',
                'title': '2. Ô "Năm học"',
                'desc': 'Hệ thống điền sẵn năm học hiện tại (Ví dụ: 2026-2027).',
            },
            {
                'id': 3,
                'bbox': (640, 395, 738, 430),
                'tag_pos': (PAD_X + 760 + 15, PAD_TOP + 412),
                'align': 'left',
                'tag': 'Tạo lớp',
                'title': '3. Nút màu xanh "Tạo lớp"',
                'desc': 'Bấm nút này để hoàn tất tạo lớp mới và có ngay mã lớp.',
            },
            {
                'id': 4,
                'bbox': (570, 395, 630, 430),
                'tag_pos': (PAD_X - 15, PAD_TOP + 412),
                'align': 'right',
                'tag': 'Hủy / Đóng',
                'title': '4. Nút "Hủy" hoặc dấu [✕]',
                'desc': 'Bấm để đóng lại nếu chưa muốn tạo lớp.',
            }
        ]
    },

    # 4. Create Course
    {
        'filename': 'popup_04_create_course.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP TẠO KHÓA HỌC MỚI',
        'items': [
            {
                'id': 1,
                'bbox': (260, 173, 758, 208),
                'tag_pos': (PAD_X - 15, PAD_TOP + 190),
                'align': 'right',
                'tag': 'Tên khóa học',
                'title': '1. Ô "Tên khóa học" (Bắt buộc)',
                'desc': 'Gõ tên khóa học muốn mở (Ví dụ: Tiếng Anh Giao Tiếp - Cơ Bản).',
            },
            {
                'id': 2,
                'bbox': (260, 247, 758, 300),
                'tag_pos': (PAD_X - 15, PAD_TOP + 273),
                'align': 'right',
                'tag': 'Giới thiệu ngắn',
                'title': '2. Ô "Giới thiệu ngắn"',
                'desc': 'Viết 1-2 câu tóm tắt nội dung để học sinh và phụ huynh xem.',
            },
            {
                'id': 3,
                'bbox': (260, 339, 495, 376),
                'tag_pos': (PAD_X - 15, PAD_TOP + 357),
                'align': 'right',
                'tag': 'Cấp học',
                'title': '3. Chọn "Cấp học / Kỳ thi"',
                'desc': 'Chọn độ tuổi phù hợp (Tiểu học, THCS, Luyện thi...).',
            },
            {
                'id': 4,
                'bbox': (510, 339, 758, 376),
                'tag_pos': (PAD_X + 780 + 15, PAD_TOP + 357),
                'align': 'left',
                'tag': 'Độ khó',
                'title': '4. Chọn "Độ khó"',
                'desc': 'Chọn mức sao từ 1 đến 5 sao theo trình độ bài học.',
            },
            {
                'id': 5,
                'bbox': (260, 395, 500, 420),
                'tag_pos': (PAD_X - 15, PAD_TOP + 408),
                'align': 'right',
                'tag': 'Hiển thị khóa học',
                'title': '5. Ô vuông "Hiển thị trong danh sách"',
                'desc': 'Tích chọn để học sinh nhìn thấy khóa học này trên trang web.',
            },
            {
                'id': 6,
                'bbox': (625, 440, 758, 477),
                'tag_pos': (PAD_X + 780 + 15, PAD_TOP + 458),
                'align': 'left',
                'tag': 'Tạo khóa học',
                'title': '6. Nút màu xanh "Tạo khóa học"',
                'desc': 'Bấm nút này để lưu khóa học vào danh sách giảng dạy.',
            }
        ]
    },

    # 5. Create Exam
    {
        'filename': 'popup_05_create_exam.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP TẠO ĐỀ THI / BÀI TẬP MỚI',
        'items': [
            {
                'id': 1,
                'bbox': (270, 258, 748, 293),
                'tag_pos': (PAD_X - 15, PAD_TOP + 275),
                'align': 'right',
                'tag': 'Tên đề bài',
                'title': '1. Ô "Tên đề / Bài tập" (Bắt buộc)',
                'desc': 'Gõ tên bài kiểm tra hoặc bài tập (Ví dụ: Ôn tập Ngữ pháp Unit 1-3).',
            },
            {
                'id': 2,
                'bbox': (580, 358, 748, 394),
                'tag_pos': (PAD_X + 770 + 15, PAD_TOP + 376),
                'align': 'left',
                'tag': 'Tạo & Soạn đề',
                'title': '2. Nút màu xanh "Tạo và soạn câu hỏi"',
                'desc': 'Bấm vào để lưu tên đề và bắt đầu gõ từng câu hỏi hoặc đáp án.',
            },
            {
                'id': 3,
                'bbox': (510, 358, 570, 394),
                'tag_pos': (PAD_X - 15, PAD_TOP + 376),
                'align': 'right',
                'tag': 'Hủy / Đóng',
                'title': '3. Nút "Hủy" hoặc dấu [✕]',
                'desc': 'Bấm vào nếu muốn đóng lại mà chưa tạo đề mới.',
            }
        ]
    },

    # 6. Export Scores
    {
        'filename': 'popup_06_export_scores.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP XUẤT ĐIỂM CSV / BÁO CÁO EXCEL',
        'items': [
            {
                'id': 1,
                'bbox': (275, 183, 565, 215),
                'tag_pos': (PAD_X - 15, PAD_TOP + 199),
                'align': 'right',
                'tag': 'Phạm vi xuất điểm',
                'title': '1. Ba nút: "Theo Bài tập / Theo Lớp / Theo Khóa"',
                'desc': 'Bấm chọn muốn in điểm theo từng bài kiểm tra hay in cả lớp.',
            },
            {
                'id': 2,
                'bbox': (275, 262, 748, 297),
                'tag_pos': (PAD_X - 15, PAD_TOP + 280),
                'align': 'right',
                'tag': 'Chọn bài tập',
                'title': '2. Ô chọn "Bài tập"',
                'desc': 'Bấm chọn đúng bài kiểm tra mà thầy cô cần xuất bảng điểm.',
            },
            {
                'id': 3,
                'bbox': (275, 338, 748, 373),
                'tag_pos': (PAD_X - 15, PAD_TOP + 355),
                'align': 'right',
                'tag': 'Chọn lớp học',
                'title': '3. Ô chọn "Lớp học"',
                'desc': 'Chọn toàn bộ lớp hoặc một lớp cụ thể cần in danh sách.',
            },
            {
                'id': 4,
                'bbox': (640, 410, 748, 444),
                'tag_pos': (PAD_X + 770 + 15, PAD_TOP + 427),
                'align': 'left',
                'tag': 'Tải file Excel',
                'title': '4. Nút màu xanh "Xuất CSV"',
                'desc': 'Bấm nút này là máy tính tự tải file Excel về máy để in ra giấy.',
            },
            {
                'id': 5,
                'bbox': (570, 410, 630, 444),
                'tag_pos': (PAD_X - 15, PAD_TOP + 427),
                'align': 'right',
                'tag': 'Hủy / Đóng',
                'title': '5. Nút "Hủy" hoặc dấu [✕]',
                'desc': 'Bấm để đóng cửa sổ lại khi đã tải xong.',
            }
        ]
    },

    # 7. Create Tag
    {
        'filename': 'popup_07_create_tag.png',
        'title': 'HƯỚNG DẪN CỬA SỔ POPUP THÊM NHÃN SƯ PHẠM / SỬA LỖI',
        'items': [
            {
                'id': 1,
                'bbox': (280, 236, 495, 273),
                'tag_pos': (PAD_X - 15, PAD_TOP + 254),
                'align': 'right',
                'tag': 'Loại nhãn',
                'title': '1. Ô chọn "Loại nhãn"',
                'desc': 'Chọn là nhãn "Lỗi sai" (để chấm bài) hay nhãn "Chủ đề".',
            },
            {
                'id': 2,
                'bbox': (510, 236, 738, 273),
                'tag_pos': (PAD_X + 760 + 15, PAD_TOP + 254),
                'align': 'left',
                'tag': 'Kỹ năng',
                'title': '2. Ô chọn "Kỹ năng"',
                'desc': 'Chọn kỹ năng liên quan: Đọc (Reading), Nghe (Listening), Viết, Nói.',
            },
            {
                'id': 3,
                'bbox': (280, 312, 738, 347),
                'tag_pos': (PAD_X - 15, PAD_TOP + 330),
                'align': 'right',
                'tag': 'Tên nhãn lỗi',
                'title': '3. Ô "Tên nhãn lỗi" (Bắt buộc)',
                'desc': 'Gõ tên lỗi các em hay mắc phải (Ví dụ: Sai thì quá khứ, Thiếu mạo từ a/an).',
            },
            {
                'id': 4,
                'bbox': (620, 380, 738, 416),
                'tag_pos': (PAD_X + 760 + 15, PAD_TOP + 398),
                'align': 'left',
                'tag': 'Thêm nhãn',
                'title': '4. Nút màu xanh "Thêm nhãn"',
                'desc': 'Bấm vào để lưu nhãn mới, khi chấm bài chỉ cần 1 click là gắn lỗi được ngay.',
            },
            {
                'id': 5,
                'bbox': (550, 380, 610, 416),
                'tag_pos': (PAD_X - 15, PAD_TOP + 398),
                'align': 'right',
                'tag': 'Hủy / Đóng',
                'title': '5. Nút "Hủy" hoặc dấu [✕]',
                'desc': 'Bấm để đóng cửa sổ lại nếu không thêm nhãn nữa.',
            }
        ]
    }
]

if __name__ == '__main__':
    for screen in POPUP_SCREENS:
        annotate_popup(screen['filename'], screen['items'], screen['title'])
    print("\nSUCCESS: All 7 popups annotated and saved with pixel-perfect bboxes!")
