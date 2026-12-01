import os
from PIL import Image

def analyze_buttons(img_path):
    img = Image.open(img_path)
    w, h = img.size
    print(f"\n--- {os.path.basename(img_path)} ({w}x{h}) ---")
    
    # Let's find prominent blue/green/yellow buttons
    # Button colors in this UI:
    # 1. Primary Blue: R~20-50, G~80-130, B~220-250 (e.g. #2563EB)
    # 2. Dark Slate Sidebar: X < 160, dark blue/gray
    # 3. Yellow CTA (landing): R~240-255, G~180-210, B~50-100
    # 4. Outlined / Gray buttons: light backgrounds with border
    
    # We sample slices
    for y in range(20, h - 20, 25):
        blues = [x for x in range(w) if img.getpixel((x, y))[2] > 200 and img.getpixel((x, y))[0] < 60]
        if blues:
            print(f"  y={y}: blue x range ({min(blues)}, {max(blues)}), count={len(blues)}")

if __name__ == '__main__':
    for f in ['05_student_dashboard.png', '06_student_assignment.png', '09_teacher_dashboard.png', 
              '10_teacher_students.png', '11_teacher_courses.png', '12_teacher_exams.png',
              '13_teacher_assignments.png', '14_teacher_grading_queue.png', '15_teacher_reports.png']:
        analyze_buttons(os.path.join('screenshots', f))
