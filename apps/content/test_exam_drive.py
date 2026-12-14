import io
import json
import zipfile

from django.test import TestCase
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import User
from apps.content.models import (
    AnswerKeyOption,
    Exam,
    ExamFolder,
    ExamVersion,
    Question,
    QuestionOption,
    QuestionTag,
    Tag,
)
from apps.content.services import parse_questions


def _login_verified_owner(client, owner, password, device):
    client.get("/teacher/login/")
    client.post("/teacher/login/", {
        "owner_login_view-current_step": "auth",
        "auth-username": owner.username,
        "auth-password": password,
    })
    token = str(TOTP(device.bin_key, step=device.step, t0=device.t0, digits=device.digits).token()).zfill(device.digits)
    client.post("/teacher/login/", {
        "owner_login_view-current_step": "token",
        "token-otp_token": token,
    })


class ExamBankDriveTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner-drive",
            password="OwnerPass!2026",
            role=User.Role.OWNER,
            display_name="Cô Lan",
        )
        self.device = TOTPDevice.objects.create(user=self.owner, name="default", confirmed=True)
        _login_verified_owner(self.client, self.owner, "OwnerPass!2026", self.device)

    def _create_exam(self, title, folder=None, status=ExamVersion.Status.DRAFT, num_questions=1):
        exam = Exam.objects.create(title=title, created_by=self.owner, folder=folder)
        version = ExamVersion.objects.create(exam=exam, number=1, status=status)
        tag, _ = Tag.objects.get_or_create(kind=Tag.Kind.TOPIC, skill=Question.Skill.READING, name="Grammar")
        for idx in range(1, num_questions + 1):
            q = Question.objects.create(
                version=version,
                position=idx,
                type=Question.Type.SINGLE_CHOICE,
                skill=Question.Skill.READING,
                difficulty=Question.Difficulty.STANDARD,
                prompt=f"Question {idx} for {title}",
                max_points="1.00",
                explanation="Giải thích mẫu",
            )
            opt_a = QuestionOption.objects.create(question=q, key="A", position=1, content="Option A")
            QuestionOption.objects.create(question=q, key="B", position=2, content="Option B")
            AnswerKeyOption.objects.create(question=q, option=opt_a)
            QuestionTag.objects.create(question=q, tag=tag)
        return exam, version

    def test_folder_crud_and_safe_delete(self):
        # Create root folder
        resp = self.client.post("/teacher/exams/", {"action": "create_folder", "name": "Lớp 5"})
        self.assertEqual(resp.status_code, 302)
        root_folder = ExamFolder.objects.get(name="Lớp 5", created_by=self.owner)

        # Duplicate sibling name rejected
        self.client.post("/teacher/exams/", {"action": "create_folder", "name": "lớp 5"})
        self.assertEqual(ExamFolder.objects.filter(created_by=self.owner, archived_at__isnull=True).count(), 1)

        # Create nested subfolder
        self.client.post("/teacher/exams/", {"action": "create_folder", "name": "Học kỳ 2", "parent_id": str(root_folder.id)})
        sub = ExamFolder.objects.get(name="Học kỳ 2", parent=root_folder)

        # Rename folder
        self.client.post("/teacher/exams/", {"action": "rename_folder", "folder_id": str(sub.id), "name": "HK2 - Ôn tập"})
        sub.refresh_from_db()
        self.assertEqual(sub.name, "HK2 - Ôn tập")

        # Put exam inside subfolder, then delete subfolder -> exam moves up to root_folder
        exam, _ = self._create_exam("Đề giữa kỳ", folder=sub)
        self.client.post("/teacher/exams/", {"action": "delete_folder", "folder_id": str(sub.id)})
        sub.refresh_from_db()
        exam.refresh_from_db()
        self.assertIsNotNone(sub.archived_at)
        self.assertEqual(exam.folder_id, root_folder.id)

    def test_drag_and_drop_move_and_cycle_prevention(self):
        f1 = ExamFolder.objects.create(name="Folder A", created_by=self.owner)
        f2 = ExamFolder.objects.create(name="Folder B", parent=f1, created_by=self.owner)
        exam, _ = self._create_exam("Đề 1")

        # Move exam into f1
        resp = self.client.post(
            "/teacher/exams/move/",
            data=json.dumps({"item_type": "exam", "item_id": str(exam.id), "target_folder_id": str(f1.id)}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])
        exam.refresh_from_db()
        self.assertEqual(exam.folder_id, f1.id)

        # Move exam back to root
        resp = self.client.post(
            "/teacher/exams/move/",
            data=json.dumps({"item_type": "exam", "item_id": str(exam.id), "target_folder_id": None}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        exam.refresh_from_db()
        self.assertIsNone(exam.folder_id)

        # Cycle prevention: moving f1 into itself or descendant f2 fails with 400
        self_drop = self.client.post(
            "/teacher/exams/move/",
            data=json.dumps({"item_type": "folder", "item_id": str(f1.id), "target_folder_id": str(f1.id)}),
            content_type="application/json",
        )
        self.assertEqual(self_drop.status_code, 400)

        desc_drop = self.client.post(
            "/teacher/exams/move/",
            data=json.dumps({"item_type": "folder", "item_id": str(f1.id), "target_folder_id": str(f2.id)}),
            content_type="application/json",
        )
        self.assertEqual(desc_drop.status_code, 400)

    def test_search_returns_both_folders_and_exams_and_sorting_works(self):
        f_ielts = ExamFolder.objects.create(name="IELTS Reading", created_by=self.owner)
        f_nested = ExamFolder.objects.create(name="IELTS Speaking", parent=f_ielts, created_by=self.owner)
        self._create_exam("IELTS Test 1", folder=f_nested, status=ExamVersion.Status.PUBLISHED, num_questions=3)
        self._create_exam("Alpha Exam", status=ExamVersion.Status.DRAFT, num_questions=1)
        self._create_exam("Zebra Exam", status=ExamVersion.Status.PUBLISHED, num_questions=2)

        # Global search returns both matching folders and exams
        resp = self.client.get("/teacher/exams/?q=IELTS")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "IELTS Reading")
        self.assertContains(resp, "IELTS Speaking")
        self.assertContains(resp, "IELTS Test 1")

        # Sorting & view modes
        for sort_key in ("updated_desc", "created_desc", "created_asc", "name_asc", "name_desc", "questions_desc"):
            r = self.client.get(f"/teacher/exams/?sort={sort_key}&view=grid")
            self.assertEqual(r.status_code, 200)
        r_list = self.client.get("/teacher/exams/?view=list&status=PUBLISHED")
        self.assertEqual(r_list.status_code, 200)
        self.assertContains(r_list, "Zebra Exam")
        self.assertNotContains(r_list, "Alpha Exam")

    def test_folder_zip_download_and_exam_xlsx_roundtrip(self):
        root = ExamFolder.objects.create(name="Đề Lớp 6", created_by=self.owner)
        sub = ExamFolder.objects.create(name="Unit 1", parent=root, created_by=self.owner)
        empty_sub = ExamFolder.objects.create(name="Thư mục trống", parent=root, created_by=self.owner)
        exam_root, _ = self._create_exam("Đề tổng hợp", folder=root, num_questions=2)
        self._create_exam("Bài tập Unit 1", folder=sub, num_questions=1)

        # Download folder ZIP
        resp = self.client.get(f"/teacher/exams/folders/{root.id}/download/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/zip")

        with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
            names = zf.namelist()
            self.assertIn("Đề Lớp 6/Đề tổng hợp.xlsx", names)
            self.assertIn("Đề Lớp 6/Unit 1/Bài tập Unit 1.xlsx", names)
            self.assertIn("Đề Lớp 6/Thư mục trống/", names)
            # Round-trip check: exported XLSX parses cleanly via parse_questions
            xlsx_data = zf.read("Đề Lớp 6/Đề tổng hợp.xlsx")
            parsed_rows = parse_questions(xlsx_data, "Đề tổng hợp.xlsx")
            self.assertEqual(len(parsed_rows), 2)
            self.assertEqual(parsed_rows[0]["type"], "SINGLE_CHOICE")

        # Download empty folder directly
        empty_resp = self.client.get(f"/teacher/exams/folders/{empty_sub.id}/download/")
        self.assertEqual(empty_resp.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(empty_resp.content), "r") as zf:
            self.assertIn("Thư mục trống/", zf.namelist())

        # Download single exam XLSX
        ex_resp = self.client.get(f"/teacher/exams/{exam_root.id}/download/")
        self.assertEqual(ex_resp.status_code, 200)
        parsed = parse_questions(ex_resp.content, "de.xlsx")
        self.assertEqual(len(parsed), 2)

    def test_ownership_isolation(self):
        other = User.objects.create_user(
            username="other-user",
            password="OtherPass!2026",
            role=User.Role.STUDENT,
            display_name="Người dùng khác",
        )
        other_folder = ExamFolder.objects.create(name="Private", created_by=other)
        dl = self.client.get(f"/teacher/exams/folders/{other_folder.id}/download/")
        self.assertEqual(dl.status_code, 404)
        mv = self.client.post(
            "/teacher/exams/move/",
            data=json.dumps({"item_type": "folder", "item_id": str(other_folder.id), "target_folder_id": None}),
            content_type="application/json",
        )
        self.assertEqual(mv.status_code, 400)
