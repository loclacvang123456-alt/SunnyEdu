import os
from PIL import Image, ImageDraw, ImageFont

def build_annotated_image(input_path, output_path, items, title="HƯỚNG DẪN CHI TIẾT CÁC NÚT BẤM (DỄ HIỂU CHO KHÁCH HÀNG)"):
    img = Image.open(input_path)
    w, h = img.size

    font_path_bold = r'C:\Windows\Fonts\segoeuib.ttf'
    font_path_reg = r'C:\Windows\Fonts\segoeui.ttf'
    font_badge = ImageFont.truetype(font_path_bold, 13)
    font_title = ImageFont.truetype(font_path_bold, 14)
    font_desc = ImageFont.truetype(font_path_reg, 12)
    font_header = ImageFont.truetype(font_path_bold, 16)

    # Calculate panel height based on number of items
    # 2 columns layout
    rows = (len(items) + 1) // 2
    row_height = 56
    panel_h = max(180, 50 + rows * row_height + 20)

    canvas = Image.new('RGB', (w, h + panel_h), (248, 250, 252))
    canvas.paste(img, (0, 0))
    draw = ImageDraw.Draw(canvas)

    color_primary = (225, 29, 72) # Red/crimson #E11D48
    color_bg_white = (255, 255, 255)

    for it in items:
        bx1, by1, bx2, by2 = it['bbox']
        # Rounded outline around target button
        draw.rounded_rectangle([bx1 - 2, by1 - 2, bx2 + 2, by2 + 2], radius=6, outline=color_primary, width=3)

        # Leader line
        lx, ly = it.get('line_to', (bx2 + 40, (by1 + by2) // 2))
        start_x = bx2 + 2 if lx >= bx2 else bx1 - 2
        start_y = (by1 + by2) // 2
        draw.line([(start_x, start_y), (lx, ly)], fill=color_primary, width=2)
        draw.ellipse([start_x - 3, start_y - 3, start_x + 3, start_y + 3], fill=color_primary)

        # Callout badge/tag
        tag_text = f"[{it['id']}] {it['callout']}"
        tb = draw.textbbox((0, 0), tag_text, font=font_badge)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]

        if lx >= bx2:
            tag_rect = [lx, ly - 12, lx + tw + 16, ly + 14]
            text_pos = (lx + 8, ly - 10)
        else:
            tag_rect = [lx - tw - 16, ly - 12, lx, ly + 14]
            text_pos = (lx - tw - 8, ly - 10)

        draw.rounded_rectangle(tag_rect, radius=5, fill=color_bg_white, outline=color_primary, width=2)
        draw.text(text_pos, tag_text, font=font_badge, fill=color_primary)

    # Lower Explanation Panel
    panel_y = h
    draw.rectangle([0, panel_y, w, panel_y + 4], fill=(226, 232, 240))
    draw.rectangle([0, panel_y + 4, w, panel_y + panel_h], fill=(255, 255, 255))

    # Header
    draw.text((25, panel_y + 14), title, font=font_header, fill=(15, 23, 42))

    col1_x = 30
    col2_x = w // 2 + 15
    y_start = panel_y + 45

    for idx, it in enumerate(items):
        col = idx // rows
        row = idx % rows
        cx = col1_x if col == 0 else col2_x
        cy = y_start + row * row_height

        # Circular Badge
        draw.ellipse([cx, cy + 2, cx + 22, cy + 24], fill=color_primary)
        num_str = str(it['id'])
        ntb = draw.textbbox((0, 0), num_str, font=font_badge)
        nw = ntb[2] - ntb[0]
        draw.text((cx + (22 - nw) // 2, cy + 3), num_str, font=font_badge, fill=(255, 255, 255))

        # Title
        draw.text((cx + 30, cy + 1), it['title'], font=font_title, fill=(15, 23, 42))
        # Description
        draw.text((cx + 30, cy + 22), it['desc'], font=font_desc, fill=(71, 85, 105))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path)
    print(f"Generated: {output_path}")

if __name__ == '__main__':
    items_04 = [
        {
            'id': 1,
            'bbox': (655, 243, 880, 272),
            'line_to': (910, 230),
            'callout': 'Ô nhập Mã học sinh',
            'title': '1. Ô "Nhập mã của em"',
            'desc': 'Bấm vào đây và gõ đúng mã số được thầy cô cấp (VD: DEMO01).',
        },
        {
            'id': 2,
            'bbox': (828, 245, 862, 270),
            'line_to': (910, 268),
            'callout': 'Nút Hiện mã',
            'title': '2. Chữ "Hiện"',
            'desc': 'Bấm vào để xem rõ mã số vừa gõ xem có bị nhầm số nào không.',
        },
        {
            'id': 3,
            'bbox': (655, 274, 755, 292),
            'line_to': (555, 280),
            'callout': 'Ghi nhớ máy',
            'title': '3. Ô "Đây là máy của em"',
            'desc': 'Tích chọn ô này nếu dùng ở nhà, lần sau mở web là vào học ngay.',
        },
        {
            'id': 4,
            'bbox': (655, 304, 880, 335),
            'line_to': (910, 320),
            'callout': 'Nút Vào học',
            'title': '4. Nút màu xanh "Vào học"',
            'desc': 'Sau khi nhập mã xong, bấm nút này để bắt đầu vào làm bài.',
        },
        {
            'id': 5,
            'bbox': (725, 393, 810, 412),
            'line_to': (910, 400),
            'callout': 'Dành cho Giáo viên',
            'title': '5. Chữ "Giáo viên? Đăng nhập"',
            'desc': 'Chỉ dành cho thầy cô bấm vào để chuyển sang trang quản trị lớp.',
        }
    ]
    build_annotated_image(
        'screenshots/04_student_login.png',
        'screenshots/annotated/04_student_login.png',
        items_04,
        'HƯỚNG DẪN MÀN HÌNH ĐĂNG NHẬP HỌC SINH (DỄ HIỂU CHO KHÁCH HÀNG)'
    )
