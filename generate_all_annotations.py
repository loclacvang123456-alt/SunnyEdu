import os
import shutil
from PIL import Image, ImageDraw, ImageFont

ARTIFACT_DIR = r"C:\Users\Truong Quang Loc\.gemini\antigravity\brain\09360010-4f18-4a83-8df2-4e6e0eac9fc1"
OUTPUT_DIR = os.path.join(os.getcwd(), "screenshots", "annotated")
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

def draw_annotated_screen(filename, items, guide_title):
    src_path = os.path.join("screenshots", filename)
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

    # Clean border around the screenshot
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
        align = it.get('align', 'left') # 'left' means tag is to right of target, 'right' means to left of target

        tag_text = f"[{it['id']}] {it['tag']}"
        tb = draw.textbbox((0, 0), tag_text, font=font_tag)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]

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
        else: # center / inside element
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
        draw.text((cx + 11 - nw // 2, cy + 13 - nh // 2 - 1), n_str, font=font_badge, fill=COLOR_BG_WHITE)

        draw.text((cx + 30, cy + 1), it['title'], font=font_title, fill=COLOR_TEXT_DARK)
        draw.text((cx + 30, cy + 22), it['desc'], font=font_desc, fill=COLOR_TEXT_MUTED)

    out_path = os.path.join(OUTPUT_DIR, filename)
    canvas.save(out_path)

    artifact_copy = os.path.join(ARTIFACT_DIR, filename)
    canvas.save(artifact_copy)
    print(f"Generated: {filename}")

ALL_SCREENS = [
    # 1. Landing Page
    {
        'filename': '01_landing_page.png',
        'title': 'HƯỚNG DẪN TRANG CHỦ CHUNG (SUNNY EDU - TIẾNG ANH)',
        'items': [
            {
                'id': 1,
                'bbox': (762, 10, 828, 35),
                'tag_pos': (PAD_X + 828 + 15, PAD_TOP + 22),
                'align': 'left',
                'tag': 'Nút Vào học',
                'title': '1. Nút màu vàng "Vào học" (Góc phải trên)',
                'desc': 'Bấm vào để học sinh nhập mã cá nhân và bắt đầu làm bài.',
            },
            {
                'id': 2,
                'bbox': (695, 12, 742, 33),
                'tag_pos': (PAD_X + 718, PAD_TOP + 65),
                'align': 'center',
                'tag': 'Mục Giáo viên',
                'title': '2. Chữ "Giáo viên" trên thanh menu',
                'desc': 'Dành riêng cho thầy/cô: bấm vào để đăng nhập vào trang quản lý lớp.',
            },
            {
                'id': 3,
                'bbox': (555, 12, 608, 33),
                'tag_pos': (PAD_X + 581, PAD_TOP + 65),
                'align': 'center',
                'tag': 'Mục Khóa học',
                'title': '3. Chữ "Khóa học" trên thanh menu',
                'desc': 'Bấm vào để xem danh mục toàn bộ các khóa học tiếng Anh.',
            },
            {
                'id': 4,
                'bbox': (223, 206, 293, 234),
                'tag_pos': (PAD_X - 15, PAD_TOP + 220),
                'align': 'right',
                'tag': 'Nút Học ngay',
                'title': '4. Nút màu vàng "Học ngay" (Giữa banner)',
                'desc': 'Bấm vào đây để bắt đầu khám phá và học bài nhanh chóng.',
            }
        ]
    },

    # 2. Courses Catalog
    {
        'filename': '02_courses_catalog.png',
        'title': 'HƯỚNG DẪN DANH MỤC KHÓA HỌC (CATALOG)',
        'items': [
            {
                'id': 1,
                'bbox': (195, 185, 365, 215),
                'tag_pos': (PAD_X - 15, PAD_TOP + 200),
                'align': 'right',
                'tag': 'Ô tìm khóa học',
                'title': '1. Ô "Nhập tên khóa học"',
                'desc': 'Gõ tên khóa học muốn tìm kiếm (Ví dụ: IELTS, Lớp 3...).',
            },
            {
                'id': 2,
                'bbox': (195, 225, 365, 255),
                'tag_pos': (PAD_X - 15, PAD_TOP + 240),
                'align': 'right',
                'tag': 'Nút Tìm kiếm',
                'title': '2. Nút màu xanh đậm "Tìm kiếm"',
                'desc': 'Bấm nút này để lọc các khóa học theo từ khóa vừa gõ.',
            },
            {
                'id': 3,
                'bbox': (370, 185, 800, 215),
                'tag_pos': (PAD_X + 800 + 15, PAD_TOP + 200),
                'align': 'left',
                'tag': 'Bộ lọc theo cấp học',
                'title': '3. Các bộ lọc: Cấp học / Kỹ năng / Dạng bài',
                'desc': 'Bấm chọn cấp học (Tiểu học, THCS...) hoặc kỹ năng để xem đúng khóa.',
            },
            {
                'id': 4,
                'bbox': (185, 305, 385, 520),
                'tag_pos': (PAD_X + 285, PAD_TOP + 540),
                'align': 'center',
                'tag': 'Thẻ khóa học Demo',
                'title': '4. Thẻ thông tin khóa học',
                'desc': 'Bấm "Xem khóa học ->" để xem danh sách bài học và bài tập bên trong.',
            }
        ]
    },

    # 3. Course Detail
    {
        'filename': '03_course_detail.png',
        'title': 'HƯỚNG DẪN CHI TIẾT KHÓA HỌC',
        'items': [
            {
                'id': 1,
                'bbox': (185, 78, 255, 98),
                'tag_pos': (PAD_X - 15, PAD_TOP + 88),
                'align': 'right',
                'tag': 'Quay lại',
                'title': '1. Dòng chữ "<- Tất cả khóa học"',
                'desc': 'Bấm vào để quay lại màn hình danh mục tất cả khóa học.',
            },
            {
                'id': 2,
                'bbox': (185, 105, 805, 305),
                'tag_pos': (PAD_X + 805 + 15, PAD_TOP + 205),
                'align': 'left',
                'tag': 'Giới thiệu khóa học',
                'title': '2. Khung màu xanh giới thiệu khóa học',
                'desc': 'Tên khóa học, mục tiêu đào tạo và số lượng bài tập của khóa.',
            },
            {
                'id': 3,
                'bbox': (473, 470, 517, 497),
                'tag_pos': (PAD_X + 495, PAD_TOP + 520),
                'align': 'center',
                'tag': 'Nút Vào học',
                'title': '3. Nút màu xanh "Vào học"',
                'desc': 'Bấm nút này để đăng nhập và bắt đầu học các bài tập của khóa này.',
            }
        ]
    },

    # 4. Student Login
    {
        'filename': '04_student_login.png',
        'title': 'HƯỚNG DẪN MÀN HÌNH ĐĂNG NHẬP DÀNH CHO HỌC SINH',
        'items': [
            {
                'id': 1,
                'bbox': (640, 237, 860, 274),
                'tag_pos': (PAD_X + 530, PAD_TOP + 240),
                'align': 'right',
                'tag': 'Ô nhập Mã HS',
                'title': '1. Ô "Nhập mã của em" (Mã học sinh)',
                'desc': 'Bấm chuột vào đây rồi gõ đúng mã số được thầy cô cấp (VD: DEMO01).',
            },
            {
                'id': 2,
                'bbox': (828, 244, 856, 268),
                'tag_pos': (PAD_X + 860 + 15, PAD_TOP + 256),
                'align': 'left',
                'tag': 'Xem mã',
                'title': '2. Chữ "Hiện"',
                'desc': 'Bấm vào để hiển thị rõ các chữ/số vừa gõ, tránh bị gõ nhầm.',
            },
            {
                'id': 3,
                'bbox': (640, 274, 755, 292),
                'tag_pos': (PAD_X + 530, PAD_TOP + 283),
                'align': 'right',
                'tag': 'Ghi nhớ máy',
                'title': '3. Ô vuông "Đây là máy của em"',
                'desc': 'Tích chọn ô này nếu dùng ở nhà, lần sau mở web là vào học ngay.',
            },
            {
                'id': 4,
                'bbox': (640, 304, 860, 335),
                'tag_pos': (PAD_X + 530, PAD_TOP + 320),
                'align': 'right',
                'tag': 'Nút Vào học',
                'title': '4. Nút màu xanh "Vào học"',
                'desc': 'Sau khi nhập mã xong, bấm nút này để vào phòng học.',
            },
            {
                'id': 5,
                'bbox': (715, 393, 790, 412),
                'tag_pos': (PAD_X + 530, PAD_TOP + 400),
                'align': 'right',
                'tag': 'Trang Giáo viên',
                'title': '5. Chữ "Giáo viên? Đăng nhập"',
                'desc': 'Dành riêng cho thầy cô: bấm vào đây để chuyển sang trang quản lý lớp.',
            }
        ]
    },

    # 5. Student Dashboard
    {
        'filename': '05_student_dashboard.png',
        'title': 'HƯỚNG DẪN GÓC HỌC TẬP CỦA HỌC SINH (TRANG CHỦ HỌC SINH)',
        'items': [
            {
                'id': 1,
                'bbox': (188, 12, 248, 36),
                'tag_pos': (PAD_X - 15, PAD_TOP + 24),
                'align': 'right',
                'tag': 'Bài của em',
                'title': '1. Mục "Bài của em"',
                'desc': 'Nơi xem toàn bộ danh sách bài tập mà thầy cô đã giao.',
            },
            {
                'id': 2,
                'bbox': (258, 12, 372, 36),
                'tag_pos': (PAD_X + 315, PAD_TOP + 60),
                'align': 'center',
                'tag': 'Khóa học & Luyện nói',
                'title': '2. Menu "Khóa học" & "Luyện nói"',
                'desc': 'Bấm để đổi sang xem các khóa học khác hoặc luyện phát âm tiếng Anh.',
            },
            {
                'id': 3,
                'bbox': (168, 285, 610, 318),
                'tag_pos': (PAD_X - 15, PAD_TOP + 300),
                'align': 'right',
                'tag': 'Ô tìm bài tập',
                'title': '3. Thanh "Tìm tên bài tập..."',
                'desc': 'Gõ tên bài vào đây để tìm nhanh bài tập cần làm.',
            },
            {
                'id': 4,
                'bbox': (509, 414, 599, 447),
                'tag_pos': (PAD_X + 410, PAD_TOP + 430),
                'align': 'right',
                'tag': 'Nút Làm bài',
                'title': '4. Nút màu xanh "Làm tiếp" (hoặc Làm bài)',
                'desc': 'Bấm nút này để mở đề và bắt đầu làm bài tập ngay.',
            },
            {
                'id': 5,
                'bbox': (640, 245, 855, 460),
                'tag_pos': (PAD_X + 855 + 15, PAD_TOP + 350),
                'align': 'left',
                'tag': 'Thành tích của em',
                'title': '5. Khung "Thành tích của em"',
                'desc': 'Xem số giờ đã học và số ngày học chăm chỉ của học sinh.',
            },
            {
                'id': 6,
                'bbox': (860, 12, 918, 36),
                'tag_pos': (PAD_X + 918 + 15, PAD_TOP + 24),
                'align': 'left',
                'tag': 'Đăng xuất',
                'title': '6. Nút "Đăng xuất" (Góc phải trên)',
                'desc': 'Bấm vào đây để thoát tài khoản khi học sinh làm bài xong.',
            }
        ]
    },

    # 6. Student Assignment Start
    {
        'filename': '06_student_assignment.png',
        'title': 'HƯỚNG DẪN MÀN HÌNH BẮT ĐẦU LÀM BÀI TẬP CỦA HỌC SINH',
        'items': [
            {
                'id': 1,
                'bbox': (176, 95, 715, 137),
                'tag_pos': (PAD_X - 15, PAD_TOP + 115),
                'align': 'right',
                'tag': 'Tên bài tập',
                'title': '1. Tiêu đề bài tập',
                'desc': 'Tên của bài tập hoặc bài kiểm tra mà học sinh chuẩn bị làm.',
            },
            {
                'id': 2,
                'bbox': (176, 153, 315, 205),
                'tag_pos': (PAD_X - 15, PAD_TOP + 180),
                'align': 'right',
                'tag': 'Hạn nộp bài',
                'title': '2. Dòng "Hạn nộp" và "Hạn đóng"',
                'desc': 'Thời hạn học sinh phải hoàn thành bài nộp trước khi hết giờ.',
            },
            {
                'id': 3,
                'bbox': (176, 218, 283, 252),
                'tag_pos': (PAD_X + 283 + 15, PAD_TOP + 235),
                'align': 'left',
                'tag': 'Nút Bắt đầu',
                'title': '3. Nút màu xanh "Bắt đầu làm bài"',
                'desc': 'Bấm vào nút này để mở trang các câu hỏi và bắt đầu tính giờ làm bài.',
            },
            {
                'id': 4,
                'bbox': (188, 12, 248, 36),
                'tag_pos': (PAD_X - 15, PAD_TOP + 24),
                'align': 'right',
                'tag': 'Quay lại',
                'title': '4. Chữ "Bài của em" (Quay lại)',
                'desc': 'Bấm vào đây nếu muốn quay trở về danh sách bài tập mà chưa làm ngay.',
            }
        ]
    },

    # 7. Teacher Login Step 1
    {
        'filename': '07_teacher_login_step1.png',
        'title': 'HƯỚNG DẪN ĐĂNG NHẬP GIÁO VIÊN - BƯỚC 1 (TÀI KHOẢN & MẬT KHẨU)',
        'items': [
            {
                'id': 1,
                'bbox': (370, 196, 652, 235),
                'tag_pos': (PAD_X + 260, PAD_TOP + 215),
                'align': 'right',
                'tag': 'Tên tài khoản',
                'title': '1. Ô "Tên đăng nhập"',
                'desc': 'Bấm chuột vào đây và gõ tên tài khoản giáo viên được cấp.',
            },
            {
                'id': 2,
                'bbox': (370, 260, 652, 298),
                'tag_pos': (PAD_X + 260, PAD_TOP + 278),
                'align': 'right',
                'tag': 'Mật khẩu',
                'title': '2. Ô "Mật khẩu"',
                'desc': 'Gõ mật khẩu của thầy cô (chú ý tắt gõ dấu tiếng Việt nếu mật khẩu chữ).',
            },
            {
                'id': 3,
                'bbox': (372, 308, 454, 340),
                'tag_pos': (PAD_X + 260, PAD_TOP + 324),
                'align': 'right',
                'tag': 'Nút Đăng nhập',
                'title': '3. Nút màu xanh "Đăng nhập"',
                'desc': 'Bấm vào để hệ thống kiểm tra và chuyển sang bước nhập mã xác thực.',
            },
            {
                'id': 4,
                'bbox': (465, 365, 558, 385),
                'tag_pos': (PAD_X + 558 + 15, PAD_TOP + 375),
                'align': 'left',
                'tag': 'Về trang Học sinh',
                'title': '4. Dòng chữ "Đăng nhập học sinh"',
                'desc': 'Bấm vào đây nếu muốn quay về màn hình đăng nhập của học sinh.',
            }
        ]
    },

    # 8. Teacher Login Step 2 (OTP)
    {
        'filename': '08_teacher_login_step2_otp.png',
        'title': 'HƯỚNG DẪN ĐĂNG NHẬP GIÁO VIÊN - BƯỚC 2 (MÃ BẢO MẬT OTP)',
        'items': [
            {
                'id': 1,
                'bbox': (370, 214, 652, 252),
                'tag_pos': (PAD_X + 260, PAD_TOP + 233),
                'align': 'right',
                'tag': 'Nhập mã 6 số',
                'title': '1. Ô "Mã xác thực"',
                'desc': 'Mở ứng dụng trên điện thoại (Google Authenticator) và gõ 6 chữ số vào đây.',
            },
            {
                'id': 2,
                'bbox': (370, 264, 615, 282),
                'tag_pos': (PAD_X + 260, PAD_TOP + 273),
                'align': 'right',
                'tag': 'Ghi nhớ 30 ngày',
                'title': '2. Ô vuông "Ghi nhớ 30 ngày"',
                'desc': 'Tích chọn vào đây để trong 1 tháng tới trên máy này không cần gõ lại mã OTP.',
            },
            {
                'id': 3,
                'bbox': (372, 298, 445, 332),
                'tag_pos': (PAD_X + 260, PAD_TOP + 315),
                'align': 'right',
                'tag': 'Nút Xác nhận',
                'title': '3. Nút màu xanh "Xác nhận"',
                'desc': 'Bấm vào nút này để hoàn tất và vào thẳng trang quản lý lớp học.',
            },
            {
                'id': 4,
                'bbox': (370, 346, 652, 380),
                'tag_pos': (PAD_X + 260, PAD_TOP + 363),
                'align': 'right',
                'tag': 'Mã dự phòng',
                'title': '4. Nút "Dùng mã dự phòng"',
                'desc': 'Bấm vào đây nếu bị mất điện thoại hoặc không xem được mã 6 số.',
            }
        ]
    },

    # 9. Teacher Dashboard
    {
        'filename': '09_teacher_dashboard.png',
        'title': 'HƯỚNG DẪN BẢNG TỔNG QUAN GIÁO VIÊN (DASHBOARD)',
        'items': [
            {
                'id': 1,
                'bbox': (10, 85, 145, 450),
                'tag_pos': (PAD_X - 15, PAD_TOP + 140),
                'align': 'right',
                'tag': 'Cột Menu chức năng',
                'title': '1. Cột Menu bên trái (Thanh điều hướng)',
                'desc': 'Bấm vào từng mục để sang: Lớp học, Khóa học, Kho đề, Chấm bài, Báo cáo.',
            },
            {
                'id': 2,
                'bbox': (886, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Nút Giao bài tập',
                'title': '2. Nút màu xanh "+ Giao bài tập" (Góc phải trên)',
                'desc': 'Bấm vào đây khi thầy cô muốn chọn bài và phát đề cho học sinh làm.',
            },
            {
                'id': 3,
                'bbox': (185, 135, 440, 260),
                'tag_pos': (PAD_X + 312, PAD_TOP + 235),
                'align': 'center',
                'tag': 'Bài cần chấm',
                'title': '3. Ô màu xanh dương "Bài cần chấm"',
                'desc': 'Báo số lượng bài học sinh đã nộp đang chờ thầy cô chấm điểm.',
            },
            {
                'id': 4,
                'bbox': (455, 135, 710, 260),
                'tag_pos': (PAD_X + 582, PAD_TOP + 235),
                'align': 'center',
                'tag': 'Chưa nộp quá hạn',
                'title': '4. Ô màu cam "Chưa nộp quá hạn"',
                'desc': 'Báo số bài học sinh đã trễ hạn để thầy cô kiểm tra và nhắc nhở.',
            },
            {
                'id': 5,
                'bbox': (725, 135, 980, 260),
                'tag_pos': (PAD_X + 852, PAD_TOP + 235),
                'align': 'center',
                'tag': 'Bài đang mở',
                'title': '5. Ô màu xanh lá "Bài đang mở"',
                'desc': 'Tổng số bài tập đang mở cho các em học sinh vào làm.',
            },
            {
                'id': 6,
                'bbox': (185, 290, 980, 460),
                'tag_pos': (PAD_X + 980 + 15, PAD_TOP + 340),
                'align': 'left',
                'tag': 'Bài giao gần đây',
                'title': '6. Mục "Bài giao gần đây"',
                'desc': 'Danh sách các bài vừa giao, bấm "Chi tiết ->" để theo dõi tình hình làm bài.',
            }
        ]
    },

    # 10. Teacher Students Management
    {
        'filename': '10_teacher_students.png',
        'title': 'HƯỚNG DẪN QUẢN LÝ HỌC SINH VÀ LỚP HỌC (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (851, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Thêm học sinh mới',
                'title': '1. Nút màu xanh "+ Thêm học sinh mới"',
                'desc': 'Bấm vào đây để tạo tài khoản mới cho một học sinh.',
            },
            {
                'id': 2,
                'bbox': (185, 132, 645, 168),
                'tag_pos': (PAD_X - 15, PAD_TOP + 150),
                'align': 'right',
                'tag': 'Các tab danh mục',
                'title': '2. Các thẻ: Học sinh / Lớp / Nhập Excel',
                'desc': 'Bấm để chuyển qua xem theo lớp hoặc tải danh sách học sinh từ file Excel.',
            },
            {
                'id': 3,
                'bbox': (195, 222, 430, 257),
                'tag_pos': (PAD_X - 15, PAD_TOP + 240),
                'align': 'right',
                'tag': 'Ô tìm học sinh',
                'title': '3. Ô "Tìm theo tên hoặc mã HS"',
                'desc': 'Gõ tên hoặc mã học sinh vào đây để tìm nhanh em học sinh đó.',
            },
            {
                'id': 4,
                'bbox': (922, 222, 966, 257),
                'tag_pos': (PAD_X + 966 + 15, PAD_TOP + 240),
                'align': 'left',
                'tag': 'Nút Lọc',
                'title': '4. Nút màu xanh nhạt "Lọc"',
                'desc': 'Bấm để lọc danh sách theo đúng lớp hoặc trạng thái đang học.',
            },
            {
                'id': 5,
                'bbox': (830, 395, 875, 420),
                'tag_pos': (PAD_X + 750, PAD_TOP + 407),
                'align': 'right',
                'tag': 'Mã truy cập',
                'title': '5. Cột "Mã truy cập" (Đã cấp/Chưa cấp)',
                'desc': 'Cho biết học sinh đã có mã để đăng nhập vào học hay chưa.',
            },
            {
                'id': 6,
                'bbox': (905, 395, 955, 422),
                'tag_pos': (PAD_X + 955 + 15, PAD_TOP + 407),
                'align': 'left',
                'tag': 'Xem hồ sơ',
                'title': '6. Nút "Hồ sơ ->"',
                'desc': 'Bấm vào để xem kết quả học tập và lịch sử làm bài chi tiết của học sinh.',
            }
        ]
    },

    # 11. Teacher Courses
    {
        'filename': '11_teacher_courses.png',
        'title': 'HƯỚNG DẪN QUẢN LÝ KHÓA HỌC (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (857, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Tạo khóa học mới',
                'title': '1. Nút màu xanh "+ Tạo khóa học mới"',
                'desc': 'Bấm vào đây để tạo thêm một khóa học mới cho trung tâm/trường.',
            },
            {
                'id': 2,
                'bbox': (205, 185, 500, 460),
                'tag_pos': (PAD_X - 15, PAD_TOP + 230),
                'align': 'right',
                'tag': 'Danh sách khóa học',
                'title': '2. Cột "Khóa học"',
                'desc': 'Hiển thị tên các khóa học (Tiểu học, Luyện thi IELTS, Tuyển sinh vào 10...).',
            },
            {
                'id': 3,
                'bbox': (640, 185, 750, 460),
                'tag_pos': (PAD_X + 695, PAD_TOP + 200),
                'align': 'center',
                'tag': 'Số bài & lớp',
                'title': '3. Cột "Bài tập" và "Lớp đang mở"',
                'desc': 'Xem số lượng bài tập hiện có và bao nhiêu lớp đang được mở khóa này.',
            },
            {
                'id': 4,
                'bbox': (825, 268, 922, 295),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 281),
                'align': 'left',
                'tag': 'Quản lý bài tập',
                'title': '4. Nút "Quản lý bài tập ->"',
                'desc': 'Bấm vào để xem, thêm mới hoặc chỉnh sửa các bài tập của khóa học.',
            }
        ]
    },

    # 12. Teacher Exams / Question Bank
    {
        'filename': '12_teacher_exams.png',
        'title': 'HƯỚNG DẪN KHO ĐỀ BÀI VÀ NGÂN HÀNG CÂU HỎI (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (715, 75, 852, 110),
                'tag_pos': (PAD_X + 580, PAD_TOP + 92),
                'align': 'right',
                'tag': 'Tạo đề thủ công',
                'title': '1. Nút "+ Tạo đề / Bài tập mới"',
                'desc': 'Bấm vào đây để tự soạn đề thi mới từng câu một trên web.',
            },
            {
                'id': 2,
                'bbox': (865, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Nhập từ Excel',
                'title': '2. Nút "+ Nhập CSV/XLSX"',
                'desc': 'Bấm vào để tải cả đề bài có sẵn từ file Excel lên chỉ trong vài giây.',
            },
            {
                'id': 3,
                'bbox': (195, 172, 885, 208),
                'tag_pos': (PAD_X - 15, PAD_TOP + 190),
                'align': 'right',
                'tag': 'Ô tìm đề thi',
                'title': '3. Ô "Tìm đề theo tiêu đề"',
                'desc': 'Gõ tên đề thi vào đây để tìm nhanh đề bài đã tạo trước đó.',
            },
            {
                'id': 4,
                'bbox': (734, 305, 846, 335),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 320),
                'align': 'left',
                'tag': 'Soạn câu hỏi',
                'title': '4. Nút màu xanh "Xem & Soạn câu hỏi"',
                'desc': 'Bấm vào đây để xem nội dung đề thi, sửa câu hỏi và đáp án đúng.',
            }
        ]
    },

    # 13. Teacher Assignments
    {
        'filename': '13_teacher_assignments.png',
        'title': 'HƯỚNG DẪN QUẢN LÝ BÀI ĐÃ GIAO CHO HỌC SINH (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (894, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Giao bài mới',
                'title': '1. Nút màu xanh "Giao bài mới"',
                'desc': 'Bấm vào đây để chọn đề bài và phát bài tập cho học sinh trong lớp.',
            },
            {
                'id': 2,
                'bbox': (185, 135, 570, 170),
                'tag_pos': (PAD_X - 15, PAD_TOP + 150),
                'align': 'right',
                'tag': 'Bộ lọc trạng thái',
                'title': '2. Các nút "Tất cả / Nháp / Đã phát hành"',
                'desc': 'Bấm để lọc nhanh xem bài nào đang mở, bài nào có học sinh quá hạn.',
            },
            {
                'id': 3,
                'bbox': (685, 240, 765, 460),
                'tag_pos': (PAD_X + 725, PAD_TOP + 220),
                'align': 'center',
                'tag': 'Hạn nộp bài',
                'title': '3. Cột "Hạn nộp"',
                'desc': 'Xem ngày giờ cuối cùng học sinh phải hoàn thành bài tập.',
            },
            {
                'id': 4,
                'bbox': (790, 240, 855, 460),
                'tag_pos': (PAD_X + 822, PAD_TOP + 220),
                'align': 'center',
                'tag': 'Số lượng nộp',
                'title': '4. Cột "Đã nộp / Được giao"',
                'desc': 'Xem rõ bao nhiêu học sinh đã nộp bài (Ví dụ: 0/3 nghĩa là chưa em nào nộp).',
            },
            {
                'id': 5,
                'bbox': (900, 256, 957, 288),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 272),
                'align': 'left',
                'tag': 'Nút Quản lý',
                'title': '5. Nút "Quản lý"',
                'desc': 'Bấm vào để xem danh sách chi tiết từng học sinh nộp bài, điểm số và hạn bài.',
            }
        ]
    },

    # 14. Teacher Grading Queue
    {
        'filename': '14_teacher_grading_queue.png',
        'title': 'HƯỚNG DẪN HÀNG ĐỢI CHẤM BÀI HỌC SINH (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (185, 135, 350, 170),
                'tag_pos': (PAD_X - 15, PAD_TOP + 150),
                'align': 'right',
                'tag': 'Tab Chờ chấm',
                'title': '1. Thẻ "Chờ chấm" / "Tất cả đã nộp"',
                'desc': 'Bấm vào để lọc riêng các bài vừa nộp đang cần thầy cô chấm điểm.',
            },
            {
                'id': 2,
                'bbox': (205, 250, 560, 460),
                'tag_pos': (PAD_X - 15, PAD_TOP + 280),
                'align': 'right',
                'tag': 'Học sinh & Bài nộp',
                'title': '2. Cột "Học sinh" và "Bài giao"',
                'desc': 'Biết chính xác tên học sinh và tên bài tập mà học sinh đó đã nộp.',
            },
            {
                'id': 3,
                'bbox': (580, 250, 665, 460),
                'tag_pos': (PAD_X + 622, PAD_TOP + 220),
                'align': 'center',
                'tag': 'Giờ nộp bài',
                'title': '3. Cột "Nộp lúc"',
                'desc': 'Thời gian chính xác mà học sinh bấm gửi bài lên hệ thống.',
            },
            {
                'id': 4,
                'bbox': (880, 253, 930, 273),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 263),
                'align': 'left',
                'tag': 'Nút Chấm bài',
                'title': '4. Chữ "Chấm bài" màu xanh',
                'desc': 'Bấm vào đây để mở bài làm của học sinh, chấm điểm và viết nhận xét.',
            }
        ]
    },

    # 15. Teacher Reports
    {
        'filename': '15_teacher_reports.png',
        'title': 'HƯỚNG DẪN BÁO CÁO TIẾN BỘ HỌC SINH (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (910, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Tải file Excel',
                'title': '1. Nút "Xuất CSV" (Góc phải trên)',
                'desc': 'Bấm vào đây để tải toàn bộ bảng điểm và kết quả ra file Excel lưu trên máy.',
            },
            {
                'id': 2,
                'bbox': (195, 172, 500, 208),
                'tag_pos': (PAD_X - 15, PAD_TOP + 190),
                'align': 'right',
                'tag': 'Khoảng thời gian',
                'title': '2. Mục "Từ ngày" và "Đến ngày"',
                'desc': 'Bấm chọn ngày bắt đầu và kết thúc muốn xem kết quả học tập.',
            },
            {
                'id': 3,
                'bbox': (588, 237, 675, 272),
                'tag_pos': (PAD_X + 750, PAD_TOP + 255),
                'align': 'left',
                'tag': 'Nút Lọc',
                'title': '3. Nút màu xanh nhạt "Lọc báo cáo"',
                'desc': 'Bấm nút này sau khi chọn ngày và lớp để hệ thống hiển thị số liệu.',
            },
            {
                'id': 4,
                'bbox': (185, 320, 575, 460),
                'tag_pos': (PAD_X - 15, PAD_TOP + 350),
                'align': 'right',
                'tag': '4 Kỹ năng',
                'title': '4. Khung "4 kỹ năng (Nghe - Nói - Đọc - Viết)"',
                'desc': 'Xem mức độ thành thạo của học sinh theo từng kỹ năng tiếng Anh.',
            },
            {
                'id': 5,
                'bbox': (595, 320, 980, 460),
                'tag_pos': (PAD_X + 980 + 15, PAD_TOP + 350),
                'align': 'left',
                'tag': 'Lỗi sai phổ biến',
                'title': '5. Khung "Top lỗi sai giáo viên gắn nhãn"',
                'desc': 'Tổng hợp những lỗi các em hay sai nhất để thầy cô biết giảng lại trên lớp.',
            }
        ]
    },

    # 16. Teacher Rankings
    {
        'filename': '16_teacher_rankings.png',
        'title': 'HƯỚNG DẪN KỲ XẾP HẠNG VÀ THI ĐUA KHEN THƯỞNG (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (885, 88, 970, 112),
                'tag_pos': (PAD_X + 970 + 15, PAD_TOP + 100),
                'align': 'left',
                'tag': 'Tạo kỳ xếp hạng',
                'title': '1. Nút "Tạo kỳ xếp hạng"',
                'desc': 'Bấm vào đây để tạo bảng thi đua khen thưởng cho học sinh theo tuần/tháng.',
            },
            {
                'id': 2,
                'bbox': (185, 135, 980, 230),
                'tag_pos': (PAD_X + 980 + 15, PAD_TOP + 180),
                'align': 'left',
                'tag': 'Bảng xếp hạng',
                'title': '2. Khung danh sách kỳ xếp hạng',
                'desc': 'Nơi vinh danh các học sinh chăm chỉ đạt điểm cao nhất để trao thưởng.',
            }
        ]
    },

    # 17. Teacher Settings
    {
        'filename': '17_teacher_settings.png',
        'title': 'HƯỚNG DẪN CÀI ĐẶT TÀI KHOẢN VÀ HỆ THỐNG (GIÁO VIÊN)',
        'items': [
            {
                'id': 1,
                'bbox': (660, 75, 788, 110),
                'tag_pos': (PAD_X + 570, PAD_TOP + 92),
                'align': 'right',
                'tag': 'Xác thực lại MFA',
                'title': '1. Nút "Xác thực lại MFA"',
                'desc': 'Bấm để xác nhận mật khẩu bảo mật khi cần thay đổi thiết lập quan trọng.',
            },
            {
                'id': 2,
                'bbox': (795, 75, 982, 110),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 92),
                'align': 'left',
                'tag': 'Mã dự phòng',
                'title': '2. Nút "Quản lý TOTP & Mã dự phòng"',
                'desc': 'Bấm vào để lấy thêm mã dự phòng lưu lại phòng khi mất điện thoại.',
            },
            {
                'id': 3,
                'bbox': (822, 245, 965, 280),
                'tag_pos': (PAD_X + 982 + 15, PAD_TOP + 262),
                'align': 'left',
                'tag': 'Thêm nhãn mới',
                'title': '3. Nút màu xanh "+ Thêm nhãn (Tag) mới"',
                'desc': 'Bấm vào để tạo nhãn nhận xét lỗi bài tập (VD: Lỗi ngữ pháp, Lỗi phát âm).',
            },
            {
                'id': 4,
                'bbox': (185, 320, 980, 460),
                'tag_pos': (PAD_X - 15, PAD_TOP + 350),
                'align': 'right',
                'tag': 'Danh sách nhãn lỗi',
                'title': '4. Danh sách nhãn lỗi sư phạm',
                'desc': 'Nơi lưu các tiêu chuẩn nhận xét giúp thầy cô chấm bài nhanh và chuyên nghiệp.',
            }
        ]
    }
]

if __name__ == '__main__':
    for screen in ALL_SCREENS:
        draw_annotated_screen(screen['filename'], screen['items'], screen['title'])
    print("\nSUCCESS: All 17 screens annotated with professional padding & callouts!")
