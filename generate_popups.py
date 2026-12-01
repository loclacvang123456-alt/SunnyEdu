import os
import subprocess
import time

BASE_DIR = r"c:\work\EDUWEB"
RAW_DIR = os.path.join(BASE_DIR, "screenshots", "raw_popups")
os.makedirs(RAW_DIR, exist_ok=True)

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

COMMON_CSS = """
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 0;
    width: 1024px;
    height: 560px;
    font-family: "Segoe UI", Tahoma, sans-serif;
    overflow: hidden;
  }
  .modal-overlay {
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.65);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
    z-index: 9999;
  }
  .modal-panel {
    background: #ffffff;
    border-radius: 14px;
    box-shadow: 0 20px 50px rgba(0,0,0,0.35);
    width: 620px;
    max-width: 95vw;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    border: 1px solid #cbd5e1;
  }
  .modal-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 16px 22px;
    border-bottom: 1px solid #e2e8f0;
    background: #f8fafc;
  }
  .modal-header h2 {
    margin: 0;
    font-size: 1.15rem;
    font-weight: 700;
    color: #0f172a;
  }
  .modal-close {
    background: transparent;
    border: none;
    font-size: 20px;
    color: #64748b;
    cursor: pointer;
  }
  .modal-body {
    padding: 20px 22px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-height: 420px;
    overflow-y: auto;
  }
  .modal-footer {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
    padding: 14px 22px;
    border-top: 1px solid #e2e8f0;
    background: #f8fafc;
  }
  .field-group {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .field-group label {
    font-size: 13.5px;
    font-weight: 600;
    color: #1e293b;
  }
  .field-group input, .field-group select, .field-group textarea {
    padding: 8px 12px;
    border-radius: 6px;
    border: 1px solid #cbd5e1;
    font-size: 13.5px;
    font-family: inherit;
  }
  .grid-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }
  .checkbox-list {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 10px 12px;
    max-height: 110px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .checkbox-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13.5px;
    color: #334155;
  }
  .button {
    padding: 8px 18px;
    border-radius: 6px;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    border: none;
    font-family: inherit;
  }
  .button.primary {
    background: #2563eb;
    color: white;
  }
  .button.secondary {
    background: #e2e8f0;
    color: #334155;
  }
  .hint {
    font-size: 12px;
    color: #64748b;
    margin: 2px 0 0;
  }
"""

POPUPS = [
    # 1. Quick Assign
    {
        'id': 'popup_01_quick_assign',
        'bg': '09_teacher_dashboard.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/09_teacher_dashboard.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:680px;">
    <div class="modal-header">
      <h2>Giao bài tập cho học sinh</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="field-group">
        <label>1. Chọn bài tập cần giao:</label>
        <div class="checkbox-list">
          <label class="checkbox-item"><input type="checkbox" checked> <span>Mệnh đề quan hệ & Câu tường thuật (Lớp 8-9) · v1</span></label>
          <label class="checkbox-item"><input type="checkbox"> <span>Đại từ nhân xưng & Động từ To Be (Lớp 3-5) · v1</span></label>
          <label class="checkbox-item"><input type="checkbox"> <span>Từ vựng Màu sắc, Số đếm & Đồ chơi (Lớp 1-2) · v1</span></label>
        </div>
      </div>
      <div class="grid-2">
        <div class="field-group">
          <label>2. Lớp nhận bài:</label>
          <select>
            <option>Lớp tiếng Anh mẫu 6A (ENG-DEMO01)</option>
            <option>Lớp tiếng Anh 7B (ENG-DEMO02)</option>
          </select>
        </div>
        <div class="field-group">
          <label>3. Hạn nộp bài:</label>
          <input type="datetime-local" value="2026-11-30T21:00">
        </div>
      </div>
      <div class="grid-2">
        <div class="field-group">
          <label>4. Nộp sau hạn:</label>
          <select>
            <option>Cho phép nộp sau hạn</option>
            <option>Không cho phép (Khóa nộp)</option>
          </select>
        </div>
        <div class="field-group">
          <label>5. Cài đặt làm bài:</label>
          <label class="checkbox-item" style="margin-top:6px;"><input type="checkbox" checked> <span>Hiện kết quả đúng/sai ngay sau mỗi câu</span></label>
        </div>
      </div>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy bỏ</button>
      <button type="button" class="button primary">Phát hành bài tập</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 2. Create Student
    {
        'id': 'popup_02_create_student',
        'bg': '10_teacher_students.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/10_teacher_students.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:520px;">
    <div class="modal-header">
      <h2>Thêm học sinh mới</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="field-group">
        <label>Tên học sinh <span style="color:#dc2626">*</span></label>
        <input type="text" value="Nguyễn Văn An" placeholder="Ví dụ: Nguyễn Văn An">
        <p class="hint">Mã học sinh 6 ký tự sẽ được hệ thống tự động sinh.</p>
      </div>
      <div class="field-group">
        <label>Trường học</label>
        <select>
          <option>-- Chọn trường học (tùy chọn) --</option>
          <option selected>Trường THCS Lê Quý Đôn</option>
          <option>Trường Tiểu học Kim Đồng</option>
        </select>
      </div>
      <div class="field-group">
        <label>Lớp tiếng Anh</label>
        <select>
          <option>-- Chọn lớp tiếng Anh --</option>
          <option selected>Lớp tiếng Anh mẫu 6A (ENG-DEMO01)</option>
        </select>
      </div>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Thêm học sinh</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 3. Quick Create Class
    {
        'id': 'popup_03_quick_create_class',
        'bg': '10_teacher_students.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/10_teacher_students.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:500px;">
    <div class="modal-header">
      <h2>Tạo lớp tiếng Anh mới</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <p class="hint" style="margin-top:0">Mã lớp dạng <code>ENG-XXXXXX</code> được tạo tự động.</p>
      <div class="field-group">
        <label>Tên lớp học <span style="color:#dc2626">*</span></label>
        <input type="text" value="Lớp 6A - Thứ 3/5" placeholder="Ví dụ: Lớp 6A - Thứ 3/5">
      </div>
      <div class="field-group">
        <label>Năm học <span style="color:#dc2626">*</span></label>
        <input type="text" value="2026-2027">
      </div>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Tạo lớp</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 4. Create Course
    {
        'id': 'popup_04_create_course',
        'bg': '11_teacher_courses.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/11_teacher_courses.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:540px;">
    <div class="modal-header">
      <h2>Tạo khóa học mới</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="field-group">
        <label>Tên khóa học <span style="color:#dc2626">*</span></label>
        <input type="text" value="Tiếng Anh Giao Tiếp - Cơ Bản" placeholder="VD: Tiếng Anh Lớp 11 - Học kỳ 1">
      </div>
      <div class="field-group">
        <label>Giới thiệu ngắn</label>
        <textarea rows="2">Khóa học giúp củng cố phản xạ nghe nói và ngữ pháp căn bản.</textarea>
      </div>
      <div class="grid-2">
        <div class="field-group">
          <label>Cấp học / Kỳ thi</label>
          <select>
            <option>Tiểu học (Lớp 1-5)</option>
            <option selected>THCS (Lớp 6-9)</option>
            <option>Luyện thi IELTS</option>
          </select>
        </div>
        <div class="field-group">
          <label>Độ khó</label>
          <select>
            <option>1/5 ★ (Rất dễ)</option>
            <option selected>3/5 ★ (Trung bình)</option>
            <option>5/5 ★ (Nâng cao)</option>
          </select>
        </div>
      </div>
      <label class="checkbox-item"><input type="checkbox" checked> <span>Hiển thị trong danh sách khóa học</span></label>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Tạo khóa học</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 5. Create Exam
    {
        'id': 'popup_05_create_exam',
        'bg': '12_teacher_exams.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/12_teacher_exams.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:520px;">
    <div class="modal-header">
      <h2>Tạo đề mới</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="field-group">
        <label>Tên đề / Bài tập <span style="color:#dc2626">*</span></label>
        <input type="text" value="Ôn tập Ngữ pháp & Từ vựng Unit 1-3" placeholder="Ví dụ: Ôn tập cuối kỳ 1 - Lớp 11">
      </div>
      <p class="hint">Hệ thống sẽ chuyển ngay tới trình thêm câu hỏi cho đề này.</p>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Tạo và soạn câu hỏi</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 6. Export Scores
    {
        'id': 'popup_06_export_scores',
        'bg': '15_teacher_reports.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/15_teacher_reports.png') no-repeat top left; }}
.pills {{
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}}
.pill {{
  padding: 6px 14px;
  border-radius: 20px;
  border: 1px solid #cbd5e1;
  background: white;
  font-size: 13px;
  cursor: pointer;
}}
.pill.active {{
  background: #2563eb;
  color: white;
  border-color: #2563eb;
}}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:520px;">
    <div class="modal-header">
      <h2>Xuất điểm CSV (Excel)</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="pills">
        <button type="button" class="pill active">Theo Bài tập</button>
        <button type="button" class="pill">Theo Lớp</button>
        <button type="button" class="pill">Theo Khóa học</button>
      </div>
      <div class="field-group">
        <label>Chọn bài tập</label>
        <select>
          <option selected>Bài tập tổng hợp: Đầy đủ các dạng câu hỏi</option>
          <option>Mệnh đề quan hệ & Câu tường thuật</option>
        </select>
      </div>
      <div class="field-group">
        <label>Lớp học</label>
        <select>
          <option selected>Tất cả lớp</option>
          <option>Lớp tiếng Anh mẫu 6A</option>
        </select>
      </div>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Xuất CSV</button>
    </div>
  </div>
</div></body></html>"""
    },

    # 7. Create Tag
    {
        'id': 'popup_07_create_tag',
        'bg': '17_teacher_settings.png',
        'html': f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
{COMMON_CSS}
body {{ background: url('file:///c:/work/EDUWEB/screenshots/17_teacher_settings.png') no-repeat top left; }}
</style></head><body>
<div class="modal-overlay">
  <div class="modal-panel" style="width:500px;">
    <div class="modal-header">
      <h2>Thêm nhãn sư phạm mới</h2>
      <button type="button" class="modal-close">✕</button>
    </div>
    <div class="modal-body">
      <div class="grid-2">
        <div class="field-group">
          <label>Loại nhãn</label>
          <select>
            <option>Chủ đề (TOPIC)</option>
            <option selected>Lỗi sai (ERROR)</option>
          </select>
        </div>
        <div class="field-group">
          <label>Kỹ năng</label>
          <select>
            <option selected>READING (Đọc)</option>
            <option>LISTENING (Nghe)</option>
            <option>WRITING (Viết)</option>
            <option>SPEAKING (Nói)</option>
          </select>
        </div>
      </div>
      <div class="field-group">
        <label>Tên nhãn lỗi <span style="color:#dc2626">*</span></label>
        <input type="text" value="Past tense verb error (Sai thì quá khứ)" placeholder="VD: Câu điều kiện">
      </div>
    </div>
    <div class="modal-footer">
      <button type="button" class="button secondary">Hủy</button>
      <button type="button" class="button primary">Thêm nhãn</button>
    </div>
  </div>
</div></body></html>"""
    }
]

def generate_all_raw_popups():
    for p in POPUPS:
        html_file = os.path.join(RAW_DIR, f"{p['id']}.html")
        out_png = os.path.join(RAW_DIR, f"{p['id']}.png")
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(p['html'])
        
        # Take screenshot with Chrome headless
        ps_cmd = f'Start-Process -FilePath "{CHROME_PATH}" -ArgumentList "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=1024,560", "--screenshot={out_png}", "file:///{html_file.replace(os.sep, "/")}" -Wait'
        subprocess.run(["powershell", "-Command", ps_cmd], check=True)
        print(f"Captured: {out_png}")

if __name__ == '__main__':
    generate_all_raw_popups()
    print("All 7 raw popups captured successfully!")
