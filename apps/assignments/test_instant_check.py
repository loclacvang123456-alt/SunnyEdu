import json
import uuid
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import create_student, rotate_code
from apps.assignments.models import AssignmentRecipient
from apps.assignments.owner_services import create_draft_assignment, publish_assignment
from apps.assignments.services import start_attempt, submit_attempt
from apps.classes.models import EnglishClass, EnglishMembership
from apps.content.models import AnswerKeyOption, Exam, ExamVersion, Question, QuestionOption


class InstantCheckAndModesTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner_ic", role=User.Role.OWNER, display_name="Owner IC")
        self.student = create_student("Student IC", "IC-001", actor=self.owner)
        self.english_class = EnglishClass.objects.create(name="Class IC", code="CIC", school_year="2026-2027")
        EnglishMembership.objects.create(
            english_class=self.english_class,
            student=self.student,
            start_at=timezone.now() - timedelta(days=1),
        )

        self.exam = Exam.objects.create(created_by=self.owner, title="Mixed Exam")
        self.version = ExamVersion.objects.create(exam=self.exam, number=1, status=ExamVersion.Status.PUBLISHED)

        self.q_choice = Question.objects.create(
            version=self.version,
            position=1,
            type=Question.Type.SINGLE_CHOICE,
            skill=Question.Skill.READING,
            difficulty=Question.Difficulty.STANDARD,
            prompt="Pick A",
            max_points="1.00",
        )
        self.opt_a = QuestionOption.objects.create(question=self.q_choice, key="A", position=1, content="Apple")
        self.opt_b = QuestionOption.objects.create(question=self.q_choice, key="B", position=2, content="Banana")
        AnswerKeyOption.objects.create(question=self.q_choice, option=self.opt_a)

        self.q_word_form = Question.objects.create(
            version=self.version,
            position=2,
            type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING,
            difficulty=Question.Difficulty.STANDARD,
            prompt="She is very ___ (BEAUTY).",
            max_points="1.00",
        )
        QuestionOption.objects.create(question=self.q_word_form, key="A", position=1, content="beautiful")

        code = rotate_code(self.student, self.owner)
        login = self.client.post("/api/v1/auth/student-login/", data=json.dumps({"code": code}), content_type="application/json")
        self.assertEqual(login.status_code, 200)

    def _make_published_assignment(self, mode="EXAM", instant_feedback=False, max_attempts=1):
        now = timezone.now() - timedelta(minutes=5)
        due = now + timedelta(days=2)
        a = create_draft_assignment(
            self.owner,
            self.version.id,
            f"Assign {mode} {instant_feedback}",
            [self.english_class.id],
            now,
            due,
            mode=mode,
            instant_feedback=instant_feedback,
        )
        publish_assignment(self.owner, a.id, a.revision)
        recipient = AssignmentRecipient.objects.get(assignment=a, student=self.student)
        recipient.max_attempts = max_attempts
        recipient.save(update_fields=["max_attempts"])
        return a, recipient

    def test_word_form_check_wrong_locks_response(self):
        _, recipient = self._make_published_assignment(mode="EXAM", instant_feedback=True)
        attempt, _ = start_attempt(recipient.id, self.student)

        res = self.client.post(
            f"/api/v1/attempts/{attempt.id}/responses/{self.q_word_form.id}/check/",
            data=json.dumps({"expected_revision": 0, "text_answer": "beautifuly"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()["data"]
        self.assertFalse(data["feedback"]["correct"])
        self.assertEqual(data["feedback"]["correct_answer"], "beautiful")

        # Subsequent PUT save must be rejected with 409 because response is locked after check
        save_res = self.client.put(
            f"/api/v1/attempts/{attempt.id}/responses/{self.q_word_form.id}/",
            data=json.dumps({"expected_revision": data["response_revision"], "text_answer": "beautiful"}),
            content_type="application/json",
        )
        self.assertEqual(save_res.status_code, 409)

    def test_single_choice_check_and_no_early_answer_leak(self):
        _, recipient = self._make_published_assignment(mode="EXAM", instant_feedback=True)
        attempt, _ = start_attempt(recipient.id, self.student)

        detail = self.client.get(f"/api/v1/attempts/{attempt.id}/").json()["data"]
        self.assertTrue(detail["instant_feedback"])
        for q in detail["questions"]:
            self.assertNotIn("correct_option_ids", q)
            self.assertIsNone(q["feedback"])

        res = self.client.post(
            f"/api/v1/attempts/{attempt.id}/responses/{self.q_choice.id}/check/",
            data=json.dumps({"expected_revision": 0, "option_ids": [str(self.opt_a.id)]}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        fb = res.json()["data"]["feedback"]
        self.assertTrue(fb["correct"])
        self.assertEqual(fb["correct_option_ids"], [str(self.opt_a.id)])

    def test_instant_feedback_always_enabled_for_exam_and_practice(self):
        a_exam, rec_exam = self._make_published_assignment(mode="EXAM", instant_feedback=False)
        self.assertTrue(a_exam.shows_instant_feedback)
        attempt, _ = start_attempt(rec_exam.id, self.student)

        res = self.client.post(
            f"/api/v1/attempts/{attempt.id}/responses/{self.q_choice.id}/check/",
            data=json.dumps({"expected_revision": 0, "option_ids": [str(self.opt_a.id)]}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["data"]["feedback"]["correct"])

    def test_time_limit_default_and_question_type_clustering_with_game_themes(self):
        # Add extra SINGLE_CHOICE and WORD_FORM interleaved by position
        q3 = Question.objects.create(
            version=self.version, position=3, type=Question.Type.SINGLE_CHOICE,
            skill=Question.Skill.READING, difficulty=Question.Difficulty.STANDARD,
            prompt="Pick C", max_points="1.00",
        )
        o3a = QuestionOption.objects.create(question=q3, key="A", position=1, content="Cat")
        QuestionOption.objects.create(question=q3, key="B", position=2, content="Dog")
        AnswerKeyOption.objects.create(question=q3, option=o3a)

        q4 = Question.objects.create(
            version=self.version, position=4, type=Question.Type.WORD_FORM,
            skill=Question.Skill.WRITING, difficulty=Question.Difficulty.STANDARD,
            prompt="He ___ (RUN).", max_points="1.00",
        )
        QuestionOption.objects.create(question=q4, key="A", position=1, content="runs")

        a, recipient = self._make_published_assignment(mode="EXAM")
        self.assertEqual(a.time_limit_minutes, 60)
        attempt, _ = start_attempt(recipient.id, self.student)

        detail = self.client.get(f"/api/v1/attempts/{attempt.id}/").json()["data"]
        self.assertEqual(detail["time_limit_minutes"], 60)
        self.assertIn("expires_at", detail)
        self.assertIn("server_now", detail)

        types = [q["type"] for q in detail["questions"]]
        # SINGLE_CHOICE grouped together first, followed by WORD_FORM grouped together
        self.assertEqual(types, ["SINGLE_CHOICE", "SINGLE_CHOICE", "WORD_FORM", "WORD_FORM"])
        for q in detail["questions"][:2]:
            self.assertIn(q["game_theme"], ("hurdle", "pirate", "archery", "rocket"))
        for q in detail["questions"][2:]:
            self.assertIsNone(q["game_theme"])

    def test_practice_unlimited_attempts_and_exam_limited_attempts(self):
        _, practice_recipient = self._make_published_assignment(mode="PRACTICE", instant_feedback=False)
        for expected_no in range(1, 8):
            att, created = start_attempt(practice_recipient.id, self.student)
            self.assertTrue(created)
            self.assertEqual(att.attempt_no, expected_no)
            submit_attempt(att.id, self.student, att.revision, uuid.uuid4())

        _, exam_recipient = self._make_published_assignment(mode="EXAM", max_attempts=2)
        att1, created1 = start_attempt(exam_recipient.id, self.student)
        self.assertTrue(created1)
        submit_attempt(att1.id, self.student, att1.revision, uuid.uuid4())

        att2, created2 = start_attempt(exam_recipient.id, self.student)
        self.assertTrue(created2)
        self.assertEqual(att2.attempt_no, 2)
        submit_attempt(att2.id, self.student, att2.revision, uuid.uuid4())

        att3, created3 = start_attempt(exam_recipient.id, self.student)
        self.assertFalse(created3)
        self.assertEqual(att3.id, att2.id)

    def test_attempt_detail_positions_and_question_set(self):
        _, recipient = self._make_published_assignment(mode="PRACTICE")
        attempt, _ = start_attempt(recipient.id, self.student)

        detail = self.client.get(f"/api/v1/attempts/{attempt.id}/").json()["data"]
        positions = [q["position"] for q in detail["questions"]]
        question_ids = {q["question_id"] for q in detail["questions"]}
        self.assertEqual(positions, [1, 2])
        self.assertEqual(question_ids, {str(self.q_choice.id), str(self.q_word_form.id)})
