"""Idempotent command to seed a 4-question Listening & Speaking demo assignment."""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.assignments.models import Assignment, AssignmentRecipient
from apps.content.models import (
    AnswerKeyOption, Exam, ExamVersion, Passage, Question, QuestionOption, RubricCriterion,
)
from apps.content.tts_service import ensure_prompt_audio

EXAM_TITLE = 'Bài test Nghe & Nói (Listening & Speaking Demo)'
RUBRIC_DEFAULTS = [
    ('pronunciation', 'Phát âm'),
    ('fluency', 'Độ trôi chảy'),
    ('completeness', 'Độ đầy đủ'),
    ('intonation', 'Ngữ điệu'),
]


class Command(BaseCommand):
    help = 'Seed a 4-question Listening & Speaking demo assignment (2 Listening + 2 Speaking) with cached edge-tts audio.'

    def handle(self, *args, **options):
        owner = User.objects.filter(role=User.Role.OWNER, status=User.Status.ACTIVE).first()
        if not owner:
            owner = User.objects.create_user(
                username='teacher_demo',
                role=User.Role.OWNER,
                display_name='Giáo viên Demo',
                is_staff=True,
            )
            owner.set_password('TeacherDemo123!')
            owner.save(update_fields=['password'])

        students = list(User.objects.filter(role=User.Role.STUDENT, status=User.Status.ACTIVE))
        if not students:
            student = User.objects.create_user(
                username='student_demo',
                role=User.Role.STUDENT,
                display_name='Học sinh Demo',
            )
            student.set_password('StudentDemo123!')
            student.save(update_fields=['password'])
            students = [student]

        # Generate & cache 4 English MP3 files via edge-tts
        clips = {
            'L1': 'Hello! My name is Lucy. I am eight years old and I have a cute brown dog.',
            'L2': 'Every Sunday morning, Tom goes to the park with his father to ride his bike.',
            'S1': 'Hello, my name is Tom. I like reading books.',
            'S2': 'The weather is sunny and warm today.',
        }
        assets = {key: ensure_prompt_audio(owner, text) for key, text in clips.items()}

        now = timezone.now()
        with transaction.atomic():
            exam, _ = Exam.objects.get_or_create(
                title=EXAM_TITLE,
                defaults={'created_by': owner},
            )
            version, created_ver = ExamVersion.objects.get_or_create(
                exam=exam,
                number=1,
                defaults={'status': ExamVersion.Status.PUBLISHED, 'published_at': now},
            )
            if not created_ver:
                version.status = ExamVersion.Status.PUBLISHED
                version.published_at = version.published_at or now
                version.save(update_fields=['status', 'published_at'])

            passages = {}
            for ref, text in clips.items():
                passage, _ = Passage.objects.update_or_create(
                    version=version,
                    ref=ref,
                    defaults={'text_body': '', 'audio_asset': assets[ref], 'transcript': text},
                )
                passages[ref] = passage

            # Q1: Listening 1
            q1, _ = Question.objects.update_or_create(
                version=version,
                position=1,
                defaults={
                    'type': Question.Type.SINGLE_CHOICE,
                    'skill': Question.Skill.LISTENING,
                    'difficulty': Question.Difficulty.FOUNDATION,
                    'prompt': 'Nghe đoạn âm thanh và chọn con vật bạn Lucy nuôi:',
                    'max_points': Decimal('2.50'),
                    'passage': passages['L1'],
                    'explanation': 'Trong bài nghe: "I have a cute brown dog." (Bạn Lucy nuôi một chú chó màu nâu).',
                },
            )
            self._set_choice_options(q1, [
                ('A', 'A brown dog', True),
                ('B', 'A white cat', False),
                ('C', 'A green bird', False),
                ('D', 'A small fish', False),
            ])

            # Q2: Listening 2
            q2, _ = Question.objects.update_or_create(
                version=version,
                position=2,
                defaults={
                    'type': Question.Type.SINGLE_CHOICE,
                    'skill': Question.Skill.LISTENING,
                    'difficulty': Question.Difficulty.FOUNDATION,
                    'prompt': 'Nghe đoạn âm thanh và chọn hoạt động Tom làm vào sáng Chủ nhật:',
                    'max_points': Decimal('2.50'),
                    'passage': passages['L2'],
                    'explanation': 'Trong bài nghe: "Tom goes to the park with his father to ride his bike."',
                },
            )
            self._set_choice_options(q2, [
                ('A', 'Ride his bike in the park', True),
                ('B', 'Swim at the beach', False),
                ('C', 'Play football at school', False),
                ('D', 'Read books at the library', False),
            ])

            # Q3: Speaking 1
            q3, _ = Question.objects.update_or_create(
                version=version,
                position=3,
                defaults={
                    'type': Question.Type.AUDIO,
                    'skill': Question.Skill.SPEAKING,
                    'difficulty': Question.Difficulty.FOUNDATION,
                    'prompt': 'Nghe mẫu rồi bấm micro đọc to câu tiếng Anh sau:',
                    'max_points': Decimal('2.50'),
                    'passage': passages['S1'],
                    'explanation': 'Chú ý phát âm rõ âm cuối /s/ trong từ "books" và đọc tự nhiên.',
                },
            )
            self._set_speaking_reference(q3, clips['S1'])

            # Q4: Speaking 2
            q4, _ = Question.objects.update_or_create(
                version=version,
                position=4,
                defaults={
                    'type': Question.Type.AUDIO,
                    'skill': Question.Skill.SPEAKING,
                    'difficulty': Question.Difficulty.FOUNDATION,
                    'prompt': 'Nghe mẫu rồi bấm micro đọc to câu tiếng Anh sau:',
                    'max_points': Decimal('2.50'),
                    'passage': passages['S2'],
                    'explanation': 'Chú ý âm "th" trong từ "weather" và từ "warm".',
                },
            )
            self._set_speaking_reference(q4, clips['S2'])

            assignment, _ = Assignment.objects.update_or_create(
                code='LS-DEMO1',
                defaults={
                    'title': EXAM_TITLE,
                    'version': version,
                    'status': 'PUBLISHED',
                    'mode': 'PRACTICE',
                    'instant_feedback': True,
                    'game_feedback_enabled': False,
                    'opens_at': now - timedelta(minutes=5),
                    'due_at': now + timedelta(days=30),
                    'late_until': now + timedelta(days=30),
                    'published_at': now,
                    'time_limit_minutes': 30,
                },
            )

            for student in students:
                AssignmentRecipient.objects.get_or_create(
                    assignment=assignment,
                    student=student,
                    defaults={'state': 'ASSIGNED', 'max_attempts': 5},
                )

        self.stdout.write(self.style.SUCCESS(f'Seeded demo assignment: {assignment.title}'))
        self.stdout.write(f'URL: /student/assignments/{assignment.id}/')
        self.stdout.write(f'Assigned to {len(students)} student(s): {", ".join(s.username for s in students)}')

    def _set_choice_options(self, question, items):
        AnswerKeyOption.objects.filter(question=question).delete()
        QuestionOption.objects.filter(question=question).delete()
        for pos, (key, content, is_correct) in enumerate(items, start=1):
            opt = QuestionOption.objects.create(question=question, key=key, position=pos, content=content)
            if is_correct:
                AnswerKeyOption.objects.create(question=question, option=opt)

    def _set_speaking_reference(self, question, ref_text):
        QuestionOption.objects.filter(question=question).delete()
        QuestionOption.objects.create(question=question, key='A', position=1, content=ref_text)
        for pos, (key, label) in enumerate(RUBRIC_DEFAULTS, start=1):
            RubricCriterion.objects.update_or_create(
                question=question,
                key=key,
                defaults={'position': pos, 'label': label, 'level_descriptions': {'0': 'Chưa đạt', '1': 'Đạt'}},
            )
