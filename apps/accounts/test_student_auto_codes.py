import io

from django.test import TestCase
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from openpyxl import load_workbook

from apps.accounts.models import AccessCode, User
from apps.accounts.services import create_student
from apps.classes.services import commit_student_import, preview_student_import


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


class StudentAutoAccessCodeTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner-stu-code",
            password="OwnerPass!2026",
            role=User.Role.OWNER,
            display_name="Cô Hương",
        )
        self.device = TOTPDevice.objects.create(user=self.owner, name="default", confirmed=True)
        _login_verified_owner(self.client, self.owner, "OwnerPass!2026", self.device)

    def test_create_student_and_direct_orm_auto_issue_access_code(self):
        stu = create_student("Nguyễn Minh", "HS-AUTO-01", actor=self.owner)
        active = stu.access_codes.filter(revoked_at__isnull=True).first()
        self.assertIsNotNone(active)
        self.assertTrue(active.code_display)
        self.assertEqual(stu.initial_access_code, active.code_display)

        direct_stu = User.objects.create(
            username="stu-direct-orm",
            role=User.Role.STUDENT,
            display_name="Trần Bình",
            status=User.Status.ACTIVE,
        )
        direct_code = AccessCode.objects.filter(student=direct_stu, revoked_at__isnull=True).first()
        self.assertIsNotNone(direct_code)
        self.assertTrue(direct_code.code_display)

    def test_manual_create_student_ajax_returns_access_code(self):
        resp = self.client.post(
            "/teacher/students/",
            {"action": "create_student", "display_name": "Lê Thị Hoa"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["student"]["display_name"], "Lê Thị Hoa")
        self.assertTrue(data["student"]["student_ref"])
        self.assertTrue(data["student"]["access_code"])
        self.assertIn(data["student"]["access_code"], data["student"]["login_url"])

    def test_student_import_commit_auto_issues_codes_and_returns_list(self):
        csv_bytes = (
            "student_ref,display_name,school_code,school_year,grade,school_class_name\n"
            "HS-IMP-01,Phạm Anh Tuấn,,,,\n"
            "HS-IMP-02,Đỗ Thu Trang,,,,\n"
        ).encode("utf-8")
        batch = preview_student_import(self.owner, csv_bytes, "students.csv")
        result = commit_student_import(self.owner, batch.id, batch.source_digest)
        self.assertEqual(result["created"], 2)
        self.assertEqual(len(result["students"]), 2)
        self.assertEqual(len(result["student_ids"]), 2)
        for item in result["students"]:
            self.assertTrue(item["access_code"])

    def test_student_excel_template_download(self):
        resp = self.client.get("/teacher/students/template/?format=xlsx")
        self.assertEqual(resp.status_code, 200)
        wb = load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.sheetnames, ["students"])
        headers = [cell.value for cell in wb["students"][1]]
        self.assertEqual(headers, ["student_ref", "display_name", "school_code", "school_year", "grade", "school_class_name"])
