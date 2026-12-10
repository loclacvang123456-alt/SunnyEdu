import io
import json
import tempfile
import uuid
import wave
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.assignments.models import Assignment, AssignmentRecipient, Attempt, Response
from apps.content.models import (
    AnswerKeyOption, Asset, Exam, ExamVersion, Passage, Question, QuestionOption,
)


def make_wav(frames=1600):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b'\x00\x00' * frames)
    return buf.getvalue()


class ListeningSpeakingAssignmentTests(TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.owner = User.objects.create_user(username='ls-owner', role='OWNER', display_name='Teacher')
        self.student = User.objects.create_user(username='ls-student', role='STUDENT', display_name='Student')
        self.other = User.objects.create_user(username='ls-other', role='STUDENT', display_name='Other')

        mp3_path = Path(self.tmpdir.name) / 'prompt_audio' / 'clip.mp3'
        mp3_path.parent.mkdir(parents=True, exist_ok=True)
        mp3_path.write_bytes(b'ID3MOCKMP3DATA')
        self.audio_asset = Asset.objects.create(
            uploaded_by=self.owner,
            purpose=Asset.Purpose.PROMPT_AUDIO,
            object_key='prompt_audio/clip.mp3',
            original_name='clip.mp3',
            detected_mime='audio/mpeg',
            bytes=14,
            status=Asset.Status.READY,
        )

        now = timezone.now()
        self.exam = Exam.objects.create(title='LS Demo', created_by=self.owner)
        self.version = ExamVersion.objects.create(exam=self.exam, number=1, status='PUBLISHED', published_at=now)
        self.p_listen = Passage.objects.create(version=self.version, ref='L1', audio_asset=self.audio_asset, transcript='A brown dog.')
        self.p_speak = Passage.objects.create(version=self.version, ref='S1', audio_asset=self.audio_asset, transcript='Hello world.')

        self.q_listen = Question.objects.create(
            version=self.version, position=1, type='SINGLE_CHOICE', skill='LISTENING',
            difficulty='FOUNDATION', prompt='Listen and choose:', max_points=Decimal('5.00'), passage=self.p_listen,
        )
        self.opt_ok = QuestionOption.objects.create(question=self.q_listen, key='A', position=1, content='A brown dog')
        QuestionOption.objects.create(question=self.q_listen, key='B', position=2, content='A white cat')
        AnswerKeyOption.objects.create(question=self.q_listen, option=self.opt_ok)

        self.q_speak = Question.objects.create(
            version=self.version, position=2, type='AUDIO', skill='SPEAKING',
            difficulty='FOUNDATION', prompt='Read aloud:', max_points=Decimal('5.00'), passage=self.p_speak,
        )
        QuestionOption.objects.create(question=self.q_speak, key='A', position=1, content='Hello world.')

        self.assignment = Assignment.objects.create(
            title='LS Demo', code='LSDEMO01', version=self.version, status='PUBLISHED',
            mode='PRACTICE', instant_feedback=True,
            opens_at=now - timedelta(minutes=5), due_at=now + timedelta(days=1), late_until=now + timedelta(days=1),
        )
        self.recipient = AssignmentRecipient.objects.create(assignment=self.assignment, student=self.student, state='ASSIGNED')
        self.attempt = Attempt.objects.create(recipient=self.recipient, attempt_no=1, status='IN_PROGRESS')
        self.recipient.current_attempt = self.attempt
        self.recipient.save(update_fields=['current_attempt'])
        self.r_listen = Response.objects.create(attempt=self.attempt, question=self.q_listen)
        self.r_speak = Response.objects.create(attempt=self.attempt, question=self.q_speak)

    def _login(self, user):
        client = Client()
        client.force_login(user)
        session = client.session
        now = timezone.now().isoformat()
        session['auth_epoch'] = user.auth_epoch
        session['issued_at'] = now
        session['last_activity'] = now
        session['remember_device'] = False
        session.save()
        return client

    def test_attempt_detail_and_audio_streaming(self):
        with override_settings(PRIVATE_MEDIA_ROOT=Path(self.tmpdir.name)):
            client = self._login(self.student)
            detail = client.get(f'/api/v1/attempts/{self.attempt.id}/')
            self.assertEqual(detail.status_code, 200)
            qs = detail.json()['data']['questions']
            by_type = {q['type']: q for q in qs}
            self.assertTrue(by_type['SINGLE_CHOICE']['audio_url'].endswith(f'/audio/{self.q_listen.id}/'))
            self.assertEqual(by_type['AUDIO']['speaking_reference'], 'Hello world.')

            audio_resp = client.get(by_type['SINGLE_CHOICE']['audio_url'])
            self.assertEqual(audio_resp.status_code, 200)
            self.assertEqual(b''.join(audio_resp.streaming_content), b'ID3MOCKMP3DATA')

            other_client = self._login(self.other)
            self.assertEqual(other_client.get(by_type['SINGLE_CHOICE']['audio_url']).status_code, 404)

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'})
    @patch('apps.grading.pronunciation.assess_gemini')
    def test_speak_with_gemini_and_auto_grade_submit(self, mock_gemini):
        mock_gemini.return_value = {
            'recognition': True,
            'overall_score': 80.0,
            'transcript': 'Hello world',
            'feedback_vi': 'Tốt lắm!',
            'words': [{'word': 'Hello', 'score': 80.0, 'error_type': 'None', 'phonemes': []}],
            'provider': 'gemini',
        }
        with override_settings(PRIVATE_MEDIA_ROOT=Path(self.tmpdir.name)):
            client = self._login(self.student)
            res = client.post(
                f'/api/v1/attempts/{self.attempt.id}/responses/{self.q_speak.id}/speak/',
                {'audio': SimpleUploadedFile('speaking.wav', make_wav(), content_type='audio/wav')},
            )
            self.assertEqual(res.status_code, 200)
            data = res.json()['data']
            self.assertEqual(data['feedback']['points'], '4.00')
            self.assertEqual(data['feedback']['provider'], 'gemini')

            # Submit attempt and verify auto-grading transitions to GRADED
            submit = client.post(
                f'/api/v1/attempts/{self.attempt.id}/submit/',
                data=json.dumps({'expected_attempt_revision': data['attempt_revision']}),
                content_type='application/json',
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            )
            self.assertEqual(submit.status_code, 200)
            self.assertEqual(submit.json()['data']['status'], 'GRADED')

    @patch.dict('os.environ', {'GEMINI_API_KEY': '', 'AZURE_SPEECH_KEY': '', 'AZURE_SPEECH_REGION': ''})
    def test_speak_browser_stt_fallback(self):
        with override_settings(PRIVATE_MEDIA_ROOT=Path(self.tmpdir.name)):
            client = self._login(self.student)
            res = client.post(
                f'/api/v1/attempts/{self.attempt.id}/responses/{self.q_speak.id}/speak/',
                {'transcript': 'Hello world'},
            )
            self.assertEqual(res.status_code, 200)
            fb = res.json()['data']['feedback']
            self.assertEqual(fb['provider'], 'browser_stt')
            self.assertEqual(fb['overall_score'], 100.0)
            self.assertEqual(fb['points'], '5.00')

    @patch.dict('os.environ', {'GEMINI_API_KEY': '', 'AZURE_SPEECH_KEY': '', 'AZURE_SPEECH_REGION': ''})
    def test_speaking_prompt_only_shows_as_reference(self):
        q_prompt_only = Question.objects.create(
            version=self.version, position=3, type='AUDIO', skill='SPEAKING',
            difficulty='STANDARD', prompt='This is my pencil', max_points=Decimal('1.00'),
        )
        Response.objects.create(attempt=self.attempt, question=q_prompt_only)
        with override_settings(PRIVATE_MEDIA_ROOT=Path(self.tmpdir.name)):
            client = self._login(self.student)
            detail = client.get(f'/api/v1/attempts/{self.attempt.id}/')
            self.assertEqual(detail.status_code, 200)
            by_id = {q['question_id']: q for q in detail.json()['data']['questions']}
            self.assertEqual(by_id[str(q_prompt_only.id)]['speaking_reference'], 'This is my pencil')

            res = client.post(
                f'/api/v1/attempts/{self.attempt.id}/responses/{q_prompt_only.id}/speak/',
                {'transcript': 'This is my pencil'},
            )
            self.assertEqual(res.status_code, 200)
            fb = res.json()['data']['feedback']
            self.assertEqual(fb['reference'], 'This is my pencil')
            self.assertEqual(fb['overall_score'], 100.0)

    @patch.dict('os.environ', {'GEMINI_API_KEY': '', 'AZURE_SPEECH_KEY': '', 'AZURE_SPEECH_REGION': ''})
    @override_settings(TEACHER_OTP_BYPASS=True)
    def test_owner_preview_test_endpoints_stateless(self):
        draft_version = ExamVersion.objects.create(exam=self.exam, number=2, status='DRAFT')
        q_mc = Question.objects.create(
            version=draft_version, position=1, type='SINGLE_CHOICE', skill='READING',
            difficulty='STANDARD', prompt='Choose A', max_points=Decimal('2.00'),
        )
        opt_a = QuestionOption.objects.create(question=q_mc, key='A', position=1, content='Apple')
        QuestionOption.objects.create(question=q_mc, key='B', position=2, content='Banana')
        AnswerKeyOption.objects.create(question=q_mc, option=opt_a)
        q_sp = Question.objects.create(
            version=draft_version, position=2, type='AUDIO', skill='SPEAKING',
            difficulty='STANDARD', prompt='This is my pencil', max_points=Decimal('1.00'),
        )

        counts_before = (Assignment.objects.count(), Attempt.objects.count(), Response.objects.count())
        base = f'/api/v1/owner/versions/{draft_version.id}/preview-test/'

        # Student cannot access owner preview-test API
        student_client = self._login(self.student)
        self.assertIn(student_client.get(base).status_code, (401, 403))

        owner_client = self._login(self.owner)
        detail = owner_client.get(base)
        self.assertEqual(detail.status_code, 200)
        qs = {q['question_id']: q for q in detail.json()['data']['questions']}
        self.assertEqual(qs[str(q_sp.id)]['speaking_reference'], 'This is my pencil')

        chk = owner_client.post(
            f'{base}responses/{q_mc.id}/check/',
            data=json.dumps({'option_ids': [str(opt_a.id)], 'expected_revision': 0}),
            content_type='application/json',
        )
        self.assertEqual(chk.status_code, 200)
        self.assertTrue(chk.json()['data']['feedback']['correct'])

        spk = owner_client.post(
            f'{base}responses/{q_sp.id}/speak/',
            {'transcript': 'This is my pencil'},
        )
        self.assertEqual(spk.status_code, 200)
        self.assertEqual(spk.json()['data']['feedback']['reference'], 'This is my pencil')
        self.assertEqual(spk.json()['data']['feedback']['overall_score'], 100.0)

        sub = owner_client.post(f'{base}submit/', data=json.dumps({}), content_type='application/json')
        self.assertEqual(sub.status_code, 200)
        self.assertEqual(sub.json()['data']['status'], 'GRADED')

        # Zero DB pollution
        self.assertEqual((Assignment.objects.count(), Attempt.objects.count(), Response.objects.count()), counts_before)
