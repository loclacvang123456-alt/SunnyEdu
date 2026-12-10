import json
import hashlib
import hmac
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from .models import AssignmentRecipient, Attempt, PracticeShot, Response
from .services import ConflictError, assign_game_themes, check_response, course_access_allowed, fire_practice_shot, get_speaking_reference, order_attempt_questions, start_attempt, save_response


def error(code, message, status):
    return JsonResponse({'error': {'code': code, 'message': message}}, status=status)


def student_required(request):
    return request.user.is_authenticated and request.user.role == 'STUDENT' and request.user.status == 'ACTIVE'


@never_cache
@require_GET
def assignments(request):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    rows = AssignmentRecipient.objects.filter(student=request.user, state='ASSIGNED', assignment__status='PUBLISHED').select_related('assignment').order_by('assignment__due_at')
    return JsonResponse({'data': [{'id': str(r.assignment_id), 'title': r.assignment.title, 'due_at': r.assignment.due_at.isoformat(), 'late_until': r.assignment.late_until.isoformat() if r.assignment.late_until else None, 'current_attempt_id': str(r.current_attempt_id) if r.current_attempt_id else None} for r in rows if course_access_allowed(r.assignment_id, request.user)]})


@never_cache
@require_POST
def start(request, assignment_id):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    recipient = get_object_or_404(AssignmentRecipient, assignment_id=assignment_id, student=request.user)
    try:
        attempt, created = start_attempt(recipient.id, request.user)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Bài này chưa mở hoặc đã đóng.', 403)
    return JsonResponse({'data': {'attempt_id': str(attempt.id), 'revision': attempt.revision}}, status=201 if created else 200)


@never_cache
@require_GET
def attempt_detail(request, attempt_id):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    attempt = get_object_or_404(Attempt.objects.select_related('recipient__assignment'), pk=attempt_id, recipient__student=request.user)
    if (attempt.recipient.state != 'ASSIGNED' or attempt.recipient.assignment.status != 'PUBLISHED'
            or not course_access_allowed(attempt.recipient.assignment_id, request.user)):
        return error('NOT_AVAILABLE', 'Bài này không còn khả dụng.', 403)
    assignment = attempt.recipient.assignment
    result = []
    raw_responses = list(
        attempt.responses.select_related('question__passage__audio_asset', 'practice_shot').prefetch_related('question__options', 'options', 'question__answer_keys')
    )
    responses = order_attempt_questions(attempt.id, raw_responses, lambda r: r.question)
    themes = assign_game_themes(attempt.id, [r.question for r in responses])
    for index, response in enumerate(responses, start=1):
        question = response.question
        options = list(question.options.all())
        speaking_reference = get_speaking_reference(question, options) if question.type == 'AUDIO' else ''
        if question.type == 'WORD_ORDER':
            correct_words = [option.content for option in options]
            options.sort(key=lambda option: hmac.new(settings.SECRET_KEY.encode(), f'{attempt.id}:{option.id}'.encode(), hashlib.sha256).digest())
            if [option.content for option in options] == correct_words:
                for i in range(1, len(options)):
                    if options[i].content != options[0].content:
                        options[0], options[i] = options[i], options[0]
                        break
        elif question.type in ('SINGLE_CHOICE', 'MULTIPLE_CHOICE'):
            options.sort(key=lambda option: hmac.new(settings.SECRET_KEY.encode(), f'{attempt.id}:option:{option.id}'.encode(), hashlib.sha256).digest())
        audio_url = ''
        if question.passage_id and (
            (question.passage.audio_asset_id and question.passage.audio_asset.status == 'READY')
            or (question.skill == 'LISTENING' and (question.passage.transcript or '').strip())
        ):
            audio_url = f'/api/v1/attempts/{attempt.id}/audio/{question.id}/'
        item = {'response_id': str(response.id), 'question_id': str(question.id), 'position': index, 'type': question.type, 'skill': question.skill, 'pirate_game': question.pirate_game, 'game_theme': themes.get(question.id), 'prompt': question.prompt, 'max_points': str(question.max_points), 'passage_text': question.passage.text_body if question.passage_id else '', 'audio_url': audio_url, 'speaking_reference': speaking_reference, 'options': [{'id': str(o.id), 'content': o.content} for o in options] if question.type in ('SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'STRESS_CHOICE', 'WORD_ORDER') else [], 'response_revision': response.revision, 'text_answer': response.text_answer, 'selected_options': [str(o.id) for o in response.options.all()], 'ordered_option_ids': response.ordered_option_ids if question.type == 'WORD_ORDER' else [], 'image_url': question.image_url, 'feedback': response.checked_feedback}
        try:
            shot = response.practice_shot
        except PracticeShot.DoesNotExist:
            shot = None
        item['shot'] = shot_receipt(shot) if shot else None
        if question.type == 'MATCH_IMAGE':
            images = list(question.match_images.all())
            words = list(question.match_words.all())
            images.sort(key=lambda image: hmac.new(settings.SECRET_KEY.encode(), f'{attempt.id}:image:{image.id}'.encode(), hashlib.sha256).digest())
            words.sort(key=lambda word: hmac.new(settings.SECRET_KEY.encode(), f'{attempt.id}:word:{word.id}'.encode(), hashlib.sha256).digest())
            item['match_images'] = [{'id': str(image.id), 'url': f'/api/v1/attempts/{attempt.id}/images/{image.id}/'} for image in images]
            item['match_words'] = [{'id': str(word.id), 'text': word.text} for word in words]
            item['match_pairs'] = response.match_pairs
        result.append(item)
    limit_minutes = assignment.time_limit_minutes or 60
    expires_at = attempt.started_at + timedelta(minutes=limit_minutes)
    return JsonResponse({'data': {'id': str(attempt.id), 'status': attempt.status, 'revision': attempt.revision, 'game_feedback_enabled': assignment.mode == 'PRACTICE' and assignment.game_feedback_enabled, 'instant_feedback': True, 'time_limit_minutes': limit_minutes, 'started_at': attempt.started_at.isoformat(), 'expires_at': expires_at.isoformat(), 'server_now': timezone.now().isoformat(), 'questions': result}})


def shot_receipt(shot):
    return {'option_id': str(shot.option_id), 'correct': shot.correct,
            'response_revision': shot.response_revision, 'attempt_revision': shot.attempt_revision}


@never_cache
@require_POST
def fire_shot(request, attempt_id, question_id):
    import uuid
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or type(data.get('expected_revision')) is not int or data['expected_revision'] < 0:
            raise ValueError
        option_id = uuid.UUID(data.get('option_id', ''))
        key = uuid.UUID(request.headers.get('Idempotency-Key', ''))
        shot = fire_practice_shot(attempt_id, question_id, request.user, option_id, data['expected_revision'], key)
    except (ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return error('INVALID_INPUT', 'Dữ liệu không hợp lệ.', 422)
    except (Attempt.DoesNotExist, Response.DoesNotExist):
        return error('NOT_FOUND', 'Không tìm thấy bài.', 404)
    except ConflictError as exc:
        return JsonResponse({'error': {'code': 'CONFLICT', 'message': 'Câu trả lời đã thay đổi hoặc đã bắn.', 'current_revision': exc.args[0]}}, status=409)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Câu này không cho biết kết quả ngay.', 403)
    except ValidationError as exc:
        return error('INVALID_INPUT', '; '.join(exc.messages), 422)
    return JsonResponse({'data': shot_receipt(shot)})


@never_cache
@require_http_methods(['PUT'])
def save(request, attempt_id, question_id):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or type(data.get('expected_revision')) is not int:
            raise ValueError
        response, attempt = save_response(attempt_id, question_id, request.user, data['expected_revision'], data.get('text_answer'), data.get('option_ids'), data.get('ordered_option_ids'), data.get('match_pairs'))
    except (ValueError, TypeError, json.JSONDecodeError):
        return error('INVALID_INPUT', 'Dữ liệu không hợp lệ.', 422)
    except (Attempt.DoesNotExist, Response.DoesNotExist):
        return error('NOT_FOUND', 'Không tìm thấy bài.', 404)
    except ConflictError as exc:
        return JsonResponse({'error': {'code': 'CONFLICT', 'message': 'Câu trả lời đã thay đổi.', 'current_revision': exc.args[0]}}, status=409)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Bài này không thể sửa.', 403)
    except ValidationError as exc:
        return error('INVALID_INPUT', '; '.join(exc.messages), 422)
    return JsonResponse({'data': {'response_revision': response.revision, 'attempt_revision': attempt.revision, 'saved_at': response.updated_at.isoformat()}})


@never_cache
@require_POST
def check(request, attempt_id, question_id):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or type(data.get('expected_revision')) is not int:
            raise ValueError
        response, attempt, feedback = check_response(
            attempt_id, question_id, request.user, data['expected_revision'],
            data.get('text_answer'), data.get('option_ids'), data.get('ordered_option_ids'), data.get('match_pairs'),
        )
    except (ValueError, TypeError, json.JSONDecodeError):
        return error('INVALID_INPUT', 'Dữ liệu không hợp lệ.', 422)
    except (Attempt.DoesNotExist, Response.DoesNotExist):
        return error('NOT_FOUND', 'Không tìm thấy bài.', 404)
    except ConflictError as exc:
        return JsonResponse({'error': {'code': 'CONFLICT', 'message': 'Câu trả lời đã thay đổi.', 'current_revision': exc.args[0]}}, status=409)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Câu này không hiện đáp án ngay.', 403)
    except ValidationError as exc:
        return error('INVALID_INPUT', '; '.join(exc.messages), 422)
    return JsonResponse({'data': {'response_revision': response.revision, 'attempt_revision': attempt.revision, 'feedback': feedback}})

@never_cache
@require_POST
def submit(request, attempt_id):
    import uuid
    from .services import submit_attempt
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or type(data.get('expected_attempt_revision')) is not int:
            raise ValueError
        key = uuid.UUID(request.headers.get('Idempotency-Key', ''))
        result = submit_attempt(attempt_id, request.user, data['expected_attempt_revision'], key)
    except (ValueError, TypeError, json.JSONDecodeError):
        return error('INVALID_INPUT', 'Dữ liệu không hợp lệ.', 422)
    except Attempt.DoesNotExist:
        return error('NOT_FOUND', 'Không tìm thấy bài.', 404)
    except ConflictError as exc:
        return JsonResponse({'error': {'code': 'CONFLICT', 'message': 'Bài hoặc yêu cầu nộp đã thay đổi.', 'current_revision': exc.args[0]}}, status=409)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Bài này không thể nộp.', 403)
    except ValidationError as exc:
        return error('INVALID_INPUT', '; '.join(exc.messages), 422)
    return JsonResponse({'data': result})


@never_cache
@require_POST
def reset_practice_game(request, attempt_id):
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    return error('NOT_AVAILABLE', 'Muốn làm lại, em hãy nhờ giáo viên.', 410)



@never_cache
@require_POST
def record_visibility(request, attempt_id):
    import uuid
    from django.db import transaction
    from .models import AttemptVisibilityEvent
    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    try:
        data = json.loads(request.body)
        event_id = uuid.UUID(data['id'])
        duration = data['duration_ms']
        if type(duration) is not int or not 0 <= duration <= 86400000:
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return error('INVALID_INPUT', 'Dữ liệu không hợp lệ.', 422)
    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().filter(pk=attempt_id, recipient__student=request.user).select_related('recipient__assignment').first()
        if not attempt or attempt.status != 'IN_PROGRESS' or attempt.recipient.current_attempt_id != attempt.id:
            return error('NOT_AVAILABLE', 'Bài này không còn nhận thông tin.', 403)
        if attempt.recipient.state != 'ASSIGNED' or attempt.recipient.assignment.status != 'PUBLISHED' or not course_access_allowed(attempt.recipient.assignment_id, request.user):
            return error('NOT_AVAILABLE', 'Bài này không còn khả dụng.', 403)
        event, created = AttemptVisibilityEvent.objects.get_or_create(id=event_id, defaults={'attempt': attempt, 'duration_ms': duration})
        if event.attempt_id != attempt.id or event.duration_ms != duration:
            return error('INVALID_INPUT', 'Mã ghi nhận không hợp lệ.', 409)
        if created and duration > 5000 and attempt.visibility_reviewed_at:
            attempt.visibility_reviewed_at = None
            attempt.save(update_fields=['visibility_reviewed_at'])
    return JsonResponse({'data': {'recorded': True}})


def _stream_passage_audio(request, passage, owner_user):
    import re
    from pathlib import Path
    from django.http import FileResponse, HttpResponse
    asset = passage.audio_asset if passage.audio_asset_id else None

    # One-time backfill into DB for older/SQL-seeded passages missing audio_blob; never regenerates once stored in DB.
    if (not asset or asset.status != 'READY' or not asset.audio_blob) and (passage.transcript or '').strip():
        from apps.content.tts_service import ensure_prompt_audio
        try:
            asset = ensure_prompt_audio(owner_user, passage.transcript)
            if passage.audio_asset_id != asset.id:
                passage.audio_asset = asset
                passage.save(update_fields=['audio_asset', 'updated_at'])
        except Exception:
            pass

    if not asset or asset.purpose != 'PROMPT_AUDIO' or asset.status != 'READY':
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)

    if asset.audio_blob:
        data = bytes(asset.audio_blob)
        total = len(data)
        content_type = asset.detected_mime or 'audio/wav'
        range_header = request.META.get('HTTP_RANGE', '').strip()
        match = re.match(r'^bytes=(\d*)-(\d*)$', range_header)
        if match:
            start = int(match.group(1)) if match.group(1) else 0
            end = int(match.group(2)) if match.group(2) else total - 1
            end = min(end, total - 1)
            if start > end or start >= total:
                resp = HttpResponse(status=416)
                resp['Content-Range'] = f'bytes */{total}'
                return resp
            chunk = data[start:end + 1]
            resp = HttpResponse(chunk, status=206, content_type=content_type)
            resp['Content-Range'] = f'bytes {start}-{end}/{total}'
            resp['Content-Length'] = str(len(chunk))
        else:
            resp = HttpResponse(data, content_type=content_type)
            resp['Content-Length'] = str(total)
        resp['Accept-Ranges'] = 'bytes'
        resp['Cache-Control'] = 'private, max-age=3600'
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp

    root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
    path = (root / asset.object_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    try:
        resp = FileResponse(path.open('rb'), content_type=asset.detected_mime or 'audio/mpeg')
    except OSError:
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    resp['Cache-Control'] = 'private, max-age=3600'
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


@never_cache
@require_GET
def student_audio(request, attempt_id, question_id):
    if not student_required(request):
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    attempt = Attempt.objects.select_related('recipient__assignment').filter(
        pk=attempt_id, recipient__student=request.user,
    ).first()
    if not attempt:
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    recipient = attempt.recipient
    assignment = recipient.assignment
    if (recipient.state != 'ASSIGNED' or assignment.status != 'PUBLISHED'
            or not course_access_allowed(assignment.id, request.user)):
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    response_obj = Response.objects.select_related(
        'question__passage__audio_asset', 'question__version__exam__created_by',
    ).filter(
        attempt=attempt, question_id=question_id,
    ).first()
    if not response_obj or not response_obj.question.passage_id:
        return error('NOT_FOUND', 'Không tìm thấy âm thanh.', 404)
    return _stream_passage_audio(request, response_obj.question.passage, response_obj.question.version.exam.created_by)


def _assess_speaking_audio(reference, blob, transcript, max_points):
    import os
    from decimal import Decimal
    from apps.grading.pronunciation import (
        InvalidPractice, PronunciationBusy, PronunciationUnavailable,
        assess, assess_gemini, assess_transcript, configured, gemini_configured,
    )
    from apps.grading.pronunciation_views import threshold as pronunciation_threshold

    gemini_key = os.environ.get('GEMINI_API_KEY', '')
    azure_key = os.environ.get('AZURE_SPEECH_KEY', '')
    azure_region = os.environ.get('AZURE_SPEECH_REGION', '')

    try:
        if gemini_configured(gemini_key) and blob is not None:
            result = assess_gemini(reference, blob, gemini_key)
        elif configured(azure_key, azure_region) and blob is not None:
            result = assess(reference, blob, azure_key, azure_region)
            scored = [w['score'] for w in result.get('words', []) if w.get('score') is not None]
            result['overall_score'] = round(sum(scored) / len(scored), 1) if scored else 0.0
            result['provider'] = 'azure'
        elif transcript:
            result = assess_transcript(reference, transcript)
        else:
            return None, error(
                'UNAVAILABLE',
                'Chưa cấu hình GEMINI_API_KEY để chấm phát âm bằng AI. Hãy thêm GEMINI_API_KEY vào tệp .env hoặc dùng trình duyệt Chrome/Edge để chấm nhanh.',
                503,
            )
    except PronunciationBusy:
        resp = error('BUSY', 'Hệ thống chấm nói đang bận. Em hãy thử lại sau vài giây.', 429)
        resp['Retry-After'] = '5'
        return None, resp
    except (PronunciationUnavailable, InvalidPractice):
        if transcript:
            result = assess_transcript(reference, transcript)
        else:
            return None, error('UNAVAILABLE', 'Không thể kết nối dịch vụ chấm phát âm. Em hãy thử lại nhé.', 503)

    pass_threshold = pronunciation_threshold()
    overall_score = float(result.get('overall_score') or 0)
    points = (Decimal(str(overall_score)) / Decimal('100') * max_points).quantize(Decimal('0.01'))
    points = max(Decimal('0'), min(max_points, points))
    return {
        **result,
        'reference': reference,
        'points': str(points),
        'max_points': str(max_points),
        'correct': overall_score >= pass_threshold,
        'threshold': pass_threshold,
    }, None


@never_cache
@require_POST
def speak(request, attempt_id, question_id):
    import uuid
    from pathlib import Path
    from django.db import transaction
    from apps.accounts.ratelimit import consume
    from apps.content.models import Asset
    from apps.grading.pronunciation import MAX_AUDIO_BYTES, InvalidPractice, validate_wav
    from .services import check_window

    if not student_required(request):
        return error('UNAUTHENTICATED', 'Vui lòng đăng nhập.', 401)
    attempt = Attempt.objects.select_related('recipient__assignment').filter(
        pk=attempt_id, recipient__student=request.user,
    ).first()
    if not attempt:
        return error('NOT_FOUND', 'Không tìm thấy bài.', 404)
    recipient = attempt.recipient
    if (recipient.state != 'ASSIGNED' or recipient.assignment.status != 'PUBLISHED'
            or recipient.current_attempt_id != attempt.id or attempt.status != 'IN_PROGRESS'
            or not course_access_allowed(recipient.assignment_id, request.user)):
        return error('NOT_AVAILABLE', 'Bài này không thể sửa.', 403)
    try:
        check_window(recipient)
    except PermissionDenied:
        return error('NOT_AVAILABLE', 'Đã hết thời gian làm bài.', 403)

    response_obj = Response.objects.select_related('question__passage').prefetch_related('question__options').filter(
        attempt=attempt, question_id=question_id,
    ).first()
    if not response_obj or response_obj.question.type != 'AUDIO':
        return error('NOT_FOUND', 'Không tìm thấy câu hỏi nói.', 404)

    prev_attempts = int((response_obj.checked_feedback or {}).get('attempts_used', 0)) if isinstance(response_obj.checked_feedback, dict) else 0
    max_speaking_attempts = 3  # 1 lần đọc đầu + tối đa 2 lần đọc lại
    if prev_attempts >= max_speaking_attempts:
        return error('RETRY_LIMIT', 'Em đã dùng hết 2 lượt đọc lại cho câu này.', 403)

    retry_after = consume('speaking-attempt', str(request.user.pk), 20, minutes=10)
    if retry_after:
        resp = error('RATE_LIMIT', 'Em đã thử nhiều lần. Hãy đợi một chút rồi thử lại.', 429)
        resp['Retry-After'] = str(retry_after)
        return resp

    upload = request.FILES.get('audio')
    blob = None
    if upload:
        if upload.size > MAX_AUDIO_BYTES:
            return error('INVALID_INPUT', 'Bản ghi âm quá lớn (tối đa 15 giây).', 422)
        blob = upload.read(MAX_AUDIO_BYTES + 1)
        try:
            validate_wav(blob)
        except InvalidPractice:
            return error('INVALID_INPUT', 'Tệp ghi âm không đúng định dạng WAV 16kHz.', 422)

    transcript = (request.POST.get('transcript') or '').strip()
    question = response_obj.question
    options = list(question.options.all())
    reference = get_speaking_reference(question, options)

    feedback, err_resp = _assess_speaking_audio(reference, blob, transcript, question.max_points)
    if err_resp is not None:
        return err_resp
    feedback['attempts_used'] = prev_attempts + 1
    feedback['max_attempts'] = max_speaking_attempts

    with transaction.atomic():
        attempt_locked = Attempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt_locked.status != 'IN_PROGRESS':
            return error('NOT_AVAILABLE', 'Bài này đã nộp.', 403)
        resp_locked = Response.objects.select_for_update().get(pk=response_obj.pk)
        if blob is not None:
            key_rel = f'response_audio/{uuid.uuid4()}.wav'
            root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
            dest = (root / key_rel).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(blob)
            asset = Asset.objects.create(
                uploaded_by=request.user,
                purpose=Asset.Purpose.RESPONSE_AUDIO,
                object_key=key_rel,
                original_name='speaking.wav',
                detected_mime='audio/wav',
                bytes=len(blob),
                status=Asset.Status.READY,
            )
            resp_locked.audio_asset = asset
        resp_locked.text_answer = (feedback.get('transcript') or transcript)[:1000]
        resp_locked.checked_feedback = feedback
        resp_locked.revision += 1
        resp_locked.save(update_fields=['audio_asset', 'text_answer', 'checked_feedback', 'revision', 'updated_at'])
        attempt_locked.revision += 1
        attempt_locked.save(update_fields=['revision'])

    return JsonResponse({
        'data': {
            'response_revision': resp_locked.revision,
            'attempt_revision': attempt_locked.revision,
            'feedback': feedback,
        },
    })
