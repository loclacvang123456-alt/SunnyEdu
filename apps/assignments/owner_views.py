"""Owner API views for assignments, recipients, exemptions, retakes, and answer release."""
from django.core.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.accounts.permissions import api_error, owner_api_required, read_json_body
from apps.reporting.models import RankingAssignment, RankingPeriod

from .models import Assignment, AssignmentRecipient
from .owner_services import (
    add_assignment_recipients,
    cancel_assignment,
    create_draft_assignment,
    delete_draft_assignment,
    exempt_recipient,
    extend_assignment,
    grant_retake,
    publish_assignment,
    release_answers,
    update_draft_assignment,
)


def _dt(value, required=True):
    if not value:
        if required:
            raise ValidationError("Thiếu mốc thời gian RFC3339.")
        return None
    dt = parse_datetime(str(value))
    if not dt:
        raise ValidationError("Mốc thời gian không hợp lệ.")
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return dt


def _fail(exc):
    msg = "; ".join(exc.messages)
    if "revision conflict" in msg:
        return api_error("CONFLICT", msg, 409)
    return api_error("INVALID_INPUT", msg, 422)


def _ranking_warnings(assignment_id):
    pids = RankingAssignment.objects.filter(assignment_id=assignment_id).values_list("period_id", flat=True)
    return [
        {"id": str(p.id), "name": p.name, "status": p.status}
        for p in RankingPeriod.objects.filter(pk__in=pids, status__in=("ACTIVE", "FINAL", "STALE"))
    ]


def _serialize_assignment(a, detail=False):
    data = {
        "id": str(a.id),
        "code": a.code,
        "title": a.title,
        "status": a.status,
        "revision": a.revision,
        "version_id": str(a.version_id),
        "exam_title": a.version.exam.title,
        "version_number": a.version.number,
        "opens_at": a.opens_at.isoformat(),
        "due_at": a.due_at.isoformat(),
        "late_until": a.late_until.isoformat() if a.late_until else None,
        "late_policy": a.late_policy,
        "mode": a.mode,
        "game_feedback_enabled": a.game_feedback_enabled,
        "instant_feedback": a.instant_feedback,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "answers_released_at": a.answers_released_at.isoformat() if a.answers_released_at else None,
        "recipient_count": a.recipients.count(),
    }
    if detail:
        data["ranking_warnings"] = _ranking_warnings(a.id)
        data["classes"] = [{"id": str(c.id), "code": c.code, "name": c.name} for c in a.classes.all()]
        data["recipients"] = [
            {
                "id": str(r.id),
                "student_id": str(r.student_id),
                "student_name": r.student.display_name,
                "state": r.state,
                "school_class_name": r.school_class_name_snapshot,
                "current_attempt_id": str(r.current_attempt_id) if r.current_attempt_id else None,
                "attempt_status": r.current_attempt.status if r.current_attempt_id else None,
                "attempt_no": r.current_attempt.attempt_no if r.current_attempt_id else 0,
                "is_late": r.current_attempt.is_late if r.current_attempt_id else False,
            }
            for r in a.recipients.select_related("student", "current_attempt").order_by("student__display_name")
        ]
    return data


@never_cache
@require_http_methods(["GET", "POST"])
@owner_api_required
def assignments(request):
    if request.method == "GET":
        qs = Assignment.objects.filter(version__exam__created_by=request.user).select_related("version__exam").order_by("-created_at")
        if status := request.GET.get("status"):
            qs = qs.filter(status=status)
        return JsonResponse({"data": [_serialize_assignment(a) for a in qs[:100]]})
    try:
        data = read_json_body(request)
        a = create_draft_assignment(
            request.user,
            data.get("version_id"),
            data.get("title"),
            data.get("class_ids"),
            _dt(data.get("opens_at")),
            _dt(data.get("due_at")),
            data.get("late_policy", "ALLOW"),
            _dt(data.get("late_until"), required=False),
            mode=data.get("mode", "PRACTICE"),
            game_feedback_enabled=data.get("game_feedback_enabled", False),
            instant_feedback=data.get("instant_feedback", False),
        )
        return JsonResponse({"data": _serialize_assignment(a, detail=True)}, status=201)
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_http_methods(["GET", "PATCH", "DELETE"])
@owner_api_required
def assignment_detail(request, assignment_id):
    assignment = get_object_or_404(Assignment.objects.select_related("version__exam"), pk=assignment_id, version__exam__created_by=request.user)
    if request.method == "GET":
        return JsonResponse({"data": _serialize_assignment(assignment, detail=True)})
    if request.method == "DELETE":
        try:
            delete_draft_assignment(request.user, assignment.id)
            return HttpResponse(status=204)
        except ValidationError as exc:
            return _fail(exc)
    try:
        data = read_json_body(request)
        if type(data.get("expected_revision")) is not int:
            raise ValidationError("Cần expected_revision.")
        updated = update_draft_assignment(
            request.user,
            assignment.id,
            data["expected_revision"],
            title=data.get("title"),
            class_ids=data.get("class_ids"),
            opens_at=_dt(data.get("opens_at"), required=False),
            due_at=_dt(data.get("due_at"), required=False),
            late_policy=data.get("late_policy"),
            late_until=_dt(data.get("late_until"), required=False),
            mode=data.get("mode"),
            game_feedback_enabled=data.get("game_feedback_enabled"),
            instant_feedback=data.get("instant_feedback"),
        )
        return JsonResponse({"data": _serialize_assignment(updated, detail=True)})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def assignment_publish(request, assignment_id):
    get_object_or_404(Assignment, pk=assignment_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        if type(data.get("expected_revision")) is not int:
            raise ValidationError("Cần expected_revision.")
        a = publish_assignment(request.user, assignment_id, data["expected_revision"])
        return JsonResponse({"data": _serialize_assignment(a, detail=True)})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def assignment_extend(request, assignment_id):
    get_object_or_404(Assignment, pk=assignment_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        if type(data.get("expected_revision")) is not int:
            raise ValidationError("Cần expected_revision.")
        a = extend_assignment(request.user, assignment_id, data["expected_revision"], _dt(data.get("due_at")), _dt(data.get("late_until")), data.get("reason", ""))
        return JsonResponse({"data": _serialize_assignment(a, detail=True)})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def assignment_cancel(request, assignment_id):
    get_object_or_404(Assignment, pk=assignment_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        if type(data.get("expected_revision")) is not int:
            raise ValidationError("Cần expected_revision.")
        a = cancel_assignment(request.user, assignment_id, data["expected_revision"], data.get("reason", ""))
        return JsonResponse({"data": _serialize_assignment(a, detail=True)})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def assignment_recipients(request, assignment_id):
    get_object_or_404(Assignment, pk=assignment_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        added = add_assignment_recipients(request.user, assignment_id, data.get("student_ids"), data.get("reason", ""))
        return JsonResponse({"data": {"added": len(added), "warnings": _ranking_warnings(assignment_id)}}, status=201)
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def recipient_exempt(request, recipient_id):
    get_object_or_404(AssignmentRecipient, pk=recipient_id, assignment__version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        rec = exempt_recipient(request.user, recipient_id, data.get("reason", ""))
        return JsonResponse({"data": {"id": str(rec.id), "state": rec.state, "warnings": _ranking_warnings(rec.assignment_id)}})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def recipient_retake(request, recipient_id):
    get_object_or_404(AssignmentRecipient, pk=recipient_id, assignment__version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        attempt = grant_retake(request.user, recipient_id, data.get("reason", ""))
        return JsonResponse({"data": {"attempt_id": str(attempt.id), "attempt_no": attempt.attempt_no, "warnings": _ranking_warnings(attempt.recipient.assignment_id)}}, status=201)
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_POST
@owner_api_required
def assignment_release_answers(request, assignment_id):
    get_object_or_404(Assignment, pk=assignment_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
        if type(data.get("expected_revision")) is not int:
            raise ValidationError("Cần expected_revision.")
        a = release_answers(request.user, assignment_id, data["expected_revision"])
        return JsonResponse({"data": {"id": str(a.id), "answers_released_at": a.answers_released_at.isoformat()}})
    except ValidationError as exc:
        return _fail(exc)


@never_cache
@require_GET
@owner_api_required
def version_preview_detail(request, version_id):
    import hashlib
    import hmac
    from datetime import timedelta
    from django.conf import settings
    from django.utils import timezone
    from apps.content.models import ExamVersion
    from .services import assign_game_themes, get_speaking_reference, order_attempt_questions

    version = get_object_or_404(
        ExamVersion.objects.select_related("exam"),
        pk=version_id,
        exam__created_by=request.user,
    )
    raw_questions = list(
        version.questions.select_related("passage__audio_asset")
        .prefetch_related("options", "answer_keys", "match_images__image_asset", "match_words")
        .order_by("position")
    )
    questions = order_attempt_questions(version.id, raw_questions, lambda q: q)
    themes = assign_game_themes(version.id, questions)
    result = []
    for index, question in enumerate(questions, start=1):
        options = list(question.options.all())
        speaking_reference = get_speaking_reference(question, options) if question.type == "AUDIO" else ""
        if question.type == "WORD_ORDER":
            correct_words = [option.content for option in options]
            options.sort(key=lambda option: hmac.new(settings.SECRET_KEY.encode(), f"{version.id}:{option.id}".encode(), hashlib.sha256).digest())
            if [option.content for option in options] == correct_words:
                for i in range(1, len(options)):
                    if options[i].content != options[0].content:
                        options[0], options[i] = options[i], options[0]
                        break
        elif question.type in ("SINGLE_CHOICE", "MULTIPLE_CHOICE"):
            options.sort(key=lambda option: hmac.new(settings.SECRET_KEY.encode(), f"{version.id}:option:{option.id}".encode(), hashlib.sha256).digest())
        audio_url = ""
        if question.passage_id and (
            (question.passage.audio_asset_id and question.passage.audio_asset.status == "READY")
            or (question.skill == "LISTENING" and (question.passage.transcript or "").strip())
        ):
            audio_url = f"/api/v1/owner/versions/{version.id}/preview-test/audio/{question.id}/"
        item = {
            "response_id": str(question.id),
            "question_id": str(question.id),
            "position": index,
            "type": question.type,
            "skill": question.skill,
            "pirate_game": question.pirate_game,
            "game_theme": themes.get(question.id),
            "prompt": question.prompt,
            "max_points": str(question.max_points),
            "passage_text": question.passage.text_body if question.passage_id else "",
            "audio_url": audio_url,
            "speaking_reference": speaking_reference,
            "options": [{"id": str(o.id), "content": o.content} for o in options] if question.type in ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "STRESS_CHOICE", "WORD_ORDER") else [],
            "response_revision": 0,
            "text_answer": "",
            "selected_options": [],
            "ordered_option_ids": [],
            "image_url": question.image_url,
            "feedback": None,
            "shot": None,
        }
        if question.type == "MATCH_IMAGE":
            images = list(question.match_images.all())
            words = list(question.match_words.all())
            images.sort(key=lambda image: hmac.new(settings.SECRET_KEY.encode(), f"{version.id}:image:{image.id}".encode(), hashlib.sha256).digest())
            words.sort(key=lambda word: hmac.new(settings.SECRET_KEY.encode(), f"{version.id}:word:{word.id}".encode(), hashlib.sha256).digest())
            item["match_images"] = [{"id": str(image.id), "url": f"/api/v1/owner/image-assets/{image.image_asset_id}/content/"} for image in images]
            item["match_words"] = [{"id": str(word.id), "text": word.text} for word in words]
            item["match_pairs"] = []
        result.append(item)
    now = timezone.now()
    return JsonResponse({
        "data": {
            "id": str(version.id),
            "status": "IN_PROGRESS",
            "revision": 0,
            "game_feedback_enabled": True,
            "instant_feedback": True,
            "time_limit_minutes": 60,
            "started_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=60)).isoformat(),
            "server_now": now.isoformat(),
            "questions": result,
        }
    })


@never_cache
@require_http_methods(["PUT"])
@owner_api_required
def version_preview_save(request, version_id, question_id):
    from apps.content.models import Question
    get_object_or_404(Question, pk=question_id, version_id=version_id, version__exam__created_by=request.user)
    try:
        data = read_json_body(request)
    except ValidationError as exc:
        return _fail(exc)
    rev = data.get("expected_revision", 0)
    if type(rev) is not int or rev < 0:
        rev = 0
    return JsonResponse({"data": {"response_revision": rev + 1, "attempt_revision": rev + 1}})


@never_cache
@require_POST
@owner_api_required
def version_preview_check(request, version_id, question_id):
    from apps.content.models import Question
    from .services import evaluate_question_answer
    question = get_object_or_404(
        Question.objects.select_related("passage").prefetch_related("options", "answer_keys", "match_images__answer_key", "match_images__image_asset"),
        pk=question_id,
        version_id=version_id,
        version__exam__created_by=request.user,
    )
    try:
        data = read_json_body(request)
    except ValidationError as exc:
        return _fail(exc)
    rev = data.get("expected_revision", 0)
    if type(rev) is not int or rev < 0:
        rev = 0
    try:
        graded = evaluate_question_answer(
            question,
            text_answer=data.get("text_answer", ""),
            option_ids=data.get("option_ids"),
            ordered_option_ids=data.get("ordered_option_ids"),
            match_pairs=data.get("match_pairs"),
        )
    except ValidationError as exc:
        return _fail(exc)
    if graded is None:
        return api_error("INVALID_INPUT", "Câu này giáo viên sẽ chấm thủ công, chưa có đáp án tự động.", 422)
    return JsonResponse({
        "data": {
            "response_revision": rev + 1,
            "attempt_revision": rev + 1,
            "feedback": graded[2],
        }
    })


@never_cache
@require_POST
@owner_api_required
def version_preview_speak(request, version_id, question_id):
    from apps.content.models import Question
    from apps.grading.pronunciation import MAX_AUDIO_BYTES, InvalidPractice, validate_wav
    from .services import get_speaking_reference
    from .views import _assess_speaking_audio

    question = get_object_or_404(
        Question.objects.select_related("passage").prefetch_related("options"),
        pk=question_id,
        version_id=version_id,
        version__exam__created_by=request.user,
        type="AUDIO",
    )
    upload = request.FILES.get("audio")
    blob = None
    if upload:
        if upload.size > MAX_AUDIO_BYTES:
            return api_error("INVALID_INPUT", "Bản ghi âm quá lớn (tối đa 15 giây).", 422)
        blob = upload.read(MAX_AUDIO_BYTES + 1)
        try:
            validate_wav(blob)
        except InvalidPractice:
            return api_error("INVALID_INPUT", "Tệp ghi âm không đúng định dạng WAV 16kHz.", 422)

    transcript = (request.POST.get("transcript") or "").strip()
    reference = get_speaking_reference(question, list(question.options.all()))
    feedback, err_resp = _assess_speaking_audio(reference, blob, transcript, question.max_points)
    if err_resp is not None:
        return err_resp
    feedback["attempts_used"] = 1
    feedback["max_attempts"] = 3
    return JsonResponse({
        "data": {
            "response_revision": 1,
            "attempt_revision": 1,
            "feedback": feedback,
        }
    })


@never_cache
@require_GET
@owner_api_required
def version_preview_audio(request, version_id, question_id):
    from apps.content.models import Question
    from .views import _stream_passage_audio
    question = get_object_or_404(
        Question.objects.select_related("passage__audio_asset", "version__exam__created_by"),
        pk=question_id,
        version_id=version_id,
        version__exam__created_by=request.user,
    )
    if not question.passage_id:
        return api_error("NOT_FOUND", "Không tìm thấy âm thanh.", 404)
    return _stream_passage_audio(request, question.passage, request.user)


@never_cache
@require_POST
@owner_api_required
def version_preview_submit(request, version_id):
    from django.utils import timezone
    from apps.content.models import ExamVersion
    version = get_object_or_404(ExamVersion, pk=version_id, exam__created_by=request.user)
    return JsonResponse({
        "data": {
            "attempt_id": str(version.id),
            "status": "GRADED",
            "submitted_at": timezone.now().isoformat(),
        }
    })
