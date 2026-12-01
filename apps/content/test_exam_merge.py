from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.content.editor_services import merge_questions_into_new_exam
from apps.content.models import AnswerKeyOption, Exam, ExamVersion, Question, QuestionOption


class ExamMergeTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner_merge", role=User.Role.OWNER, display_name="Owner Merge")
        self.other_owner = User.objects.create_user(username="other_merge", role=User.Role.STUDENT, display_name="Other")

        exam1 = Exam.objects.create(created_by=self.owner, title="Exam 1")
        v1 = ExamVersion.objects.create(exam=exam1, number=1, status=ExamVersion.Status.PUBLISHED)
        self.q1 = Question.objects.create(
            version=v1,
            position=1,
            type=Question.Type.SINGLE_CHOICE,
            skill=Question.Skill.READING,
            difficulty=Question.Difficulty.STANDARD,
            prompt="Question 1",
            max_points="1.00",
            image_url="/media/q1.png",
        )
        o1a = QuestionOption.objects.create(question=self.q1, key="A", position=1, content="A1")
        QuestionOption.objects.create(question=self.q1, key="B", position=2, content="B1")
        AnswerKeyOption.objects.create(question=self.q1, option=o1a)

        exam2 = Exam.objects.create(created_by=self.owner, title="Exam 2")
        v2 = ExamVersion.objects.create(exam=exam2, number=1, status=ExamVersion.Status.PUBLISHED)
        self.q2 = Question.objects.create(
            version=v2,
            position=1,
            type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING,
            difficulty=Question.Difficulty.STANDARD,
            prompt="Question 2",
            max_points="2.00",
        )
        QuestionOption.objects.create(question=self.q2, key="A", position=1, content="running")

        other_exam = Exam.objects.create(created_by=self.other_owner, title="Other Exam")
        other_v = ExamVersion.objects.create(exam=other_exam, number=1, status=ExamVersion.Status.PUBLISHED)
        self.other_q = Question.objects.create(
            version=other_v,
            position=1,
            type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING,
            difficulty=Question.Difficulty.STANDARD,
            prompt="Other Q",
            max_points="1.00",
        )

    def test_merge_questions_preserves_order_and_copies_fields(self):
        merged = merge_questions_into_new_exam(self.owner, "Merged Exam", [self.q2.id, self.q1.id])
        self.assertEqual(merged.status, ExamVersion.Status.DRAFT)
        self.assertEqual(merged.exam.title, "Merged Exam")

        questions = list(merged.questions.order_by("position"))
        self.assertEqual(len(questions), 2)
        self.assertEqual([q.position for q in questions], [1, 2])
        self.assertEqual([q.prompt for q in questions], ["Question 2", "Question 1"])
        self.assertEqual(questions[1].image_url, "/media/q1.png")
        self.assertEqual(questions[1].options.count(), 2)
        self.assertEqual(questions[1].answer_keys.count(), 1)
        self.assertEqual(questions[0].options.first().content, "running")

    def test_merge_rejects_other_owner_question(self):
        with self.assertRaises(ValidationError):
            merge_questions_into_new_exam(self.owner, "Bad Merge", [self.q1.id, self.other_q.id])

    def test_quick_search_pagination_and_question_count(self):
        self.client.force_login(self.owner)
        res = self.client.get("/api/v1/owner/exams/quick-search?offset=0&limit=1")
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertEqual(len(payload["data"]), 1)
        self.assertTrue(payload["has_more"])
        self.assertEqual(payload["next_offset"], 1)
        self.assertEqual(payload["data"][0]["question_count"], 1)

    def test_quick_assign_merge_vs_individual(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.accounts.services import create_student
        from apps.assignments.models import Assignment
        from apps.classes.models import EnglishClass, EnglishMembership

        student = create_student("HS Merge", "HSM-01", actor=self.owner)
        ec = EnglishClass.objects.create(name="Class M", code="CM1", school_year="2026-2027")
        EnglishMembership.objects.create(english_class=ec, student=student, start_at=timezone.now() - timedelta(days=1))

        self.client.force_login(self.owner)
        due_str = timezone.localtime(timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
        v1 = self.q1.version
        v2 = self.q2.version

        # 1) Merge assign -> creates 1 merged assignment with 2 questions
        res = self.client.post("/teacher/assignments/", {
            "action": "quick_assign",
            "version_ids": [str(v1.id), str(v2.id)],
            "due_at": due_str,
            "late_policy": "BLOCK",
            "mode": "EXAM",
            "max_attempts": "2",
            "class_ids": [str(ec.id)],
            "merge_assign": "1",
            "merge_title": "Đề gộp kiểm tra",
            f"merge_count_{v1.id}": "1",
            f"merge_count_{v2.id}": "1",
        })
        self.assertEqual(res.status_code, 302)
        self.assertEqual(Assignment.objects.count(), 1)
        merged_a = Assignment.objects.first()
        self.assertEqual(merged_a.title, "Đề gộp kiểm tra")
        self.assertEqual(merged_a.version.status, ExamVersion.Status.PUBLISHED)
        self.assertEqual(merged_a.version.questions.count(), 2)
        self.assertEqual(merged_a.recipients.count(), 1)

        # 2) Normal assign (no merge_assign) -> creates 2 separate assignments
        res2 = self.client.post("/teacher/assignments/", {
            "action": "quick_assign",
            "version_ids": [str(v1.id), str(v2.id)],
            "due_at": due_str,
            "late_policy": "BLOCK",
            "mode": "PRACTICE",
            "class_ids": [str(ec.id)],
        })
        self.assertEqual(res2.status_code, 302)
        self.assertEqual(Assignment.objects.count(), 3)

    def test_quick_assign_merge_manual_pick_fills_remaining_and_allows_overflow(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.accounts.services import create_student
        from apps.assignments.models import Assignment
        from apps.classes.models import EnglishClass, EnglishMembership

        v1 = self.q1.version
        v2 = self.q2.version
        q1_extra1 = Question.objects.create(
            version=v1, position=2, type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING, difficulty=Question.Difficulty.STANDARD,
            prompt="Extra 1", max_points="1.00",
        )
        QuestionOption.objects.create(question=q1_extra1, key="A", position=1, content="extra1")
        q1_extra2 = Question.objects.create(
            version=v1, position=3, type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING, difficulty=Question.Difficulty.STANDARD,
            prompt="Extra 2", max_points="1.00",
        )
        QuestionOption.objects.create(question=q1_extra2, key="A", position=1, content="extra2")

        student = create_student("HS Pick", "HSP-01", actor=self.owner)
        ec = EnglishClass.objects.create(name="Class P", code="CP1", school_year="2026-2027")
        EnglishMembership.objects.create(english_class=ec, student=student, start_at=timezone.now() - timedelta(days=1))

        self.client.force_login(self.owner)
        due_str = timezone.localtime(timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")

        # Pick 1 manual question from v1 with count=2 -> 1 manual + 1 random from v1, plus 1 from v2
        res = self.client.post("/teacher/assignments/", {
            "action": "quick_assign",
            "version_ids": [str(v1.id), str(v2.id)],
            "due_at": due_str,
            "late_policy": "BLOCK",
            "mode": "EXAM",
            "max_attempts": "1",
            "class_ids": [str(ec.id)],
            "merge_assign": "1",
            "merge_title": "Đề gộp thủ công + random",
            f"merge_count_{v1.id}": "2",
            f"merge_picked_{v1.id}": str(self.q1.id),
            f"merge_count_{v2.id}": "1",
        })
        self.assertEqual(res.status_code, 302)
        a1 = Assignment.objects.get(title="Đề gộp thủ công + random")
        prompts1 = list(a1.version.questions.values_list("prompt", flat=True))
        self.assertEqual(len(prompts1), 3)
        self.assertIn("Question 1", prompts1)
        self.assertIn("Question 2", prompts1)

        # Pick 3 manual questions from v1 even though count=1 -> backend keeps all 3 picked
        res2 = self.client.post("/teacher/assignments/", {
            "action": "quick_assign",
            "version_ids": [str(v1.id), str(v2.id)],
            "due_at": due_str,
            "late_policy": "BLOCK",
            "mode": "PRACTICE",
            "class_ids": [str(ec.id)],
            "merge_assign": "1",
            "merge_title": "Đề gộp vượt số câu",
            f"merge_count_{v1.id}": "1",
            f"merge_picked_{v1.id}": f"{self.q1.id},{q1_extra1.id},{q1_extra2.id}",
            f"merge_count_{v2.id}": "1",
        })
        self.assertEqual(res2.status_code, 302)
        a2 = Assignment.objects.get(title="Đề gộp vượt số câu")
        self.assertEqual(a2.version.questions.count(), 4)

        # AJAX merge assign returns JSON with ok=True and message
        res_ajax = self.client.post(
            "/teacher/assignments/",
            {
                "action": "quick_assign",
                "version_ids": [str(v1.id), str(v2.id)],
                "due_at": due_str,
                "late_policy": "BLOCK",
                "mode": "PRACTICE",
                "class_ids": [str(ec.id)],
                "merge_assign": "1",
                "merge_title": "Đề gộp AJAX",
                f"merge_count_{v1.id}": "1",
                f"merge_count_{v2.id}": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_ajax.status_code, 200)
        payload = res_ajax.json()
        self.assertTrue(payload["ok"])
        self.assertIn("Đề gộp AJAX", payload["message"])
        self.assertTrue(payload["redirect_url"].endswith("/teacher/assignments/"))
