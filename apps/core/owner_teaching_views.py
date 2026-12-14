"""Owner web UI views for exams, imports (T02), assignments, and grading (T03)."""
import json
from datetime import timedelta

from urllib.parse import quote, urlencode
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q, Count, Sum, Max, Exists, OuterRef, Prefetch, Subquery, IntegerField
from django.db.models.functions import Coalesce, Lower
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.models import User
from apps.accounts.permissions import owner_ui_required
from apps.assignments.models import Assignment, AssignmentClass, AssignmentRecipient, Attempt
from apps.assignments.pirate_assets import missing_game_assets
from apps.assignments.owner_services import (
    add_assignment_recipients,
    assign_targets_with_schedule,
    cancel_assignment,
    create_draft_assignment,
    exempt_recipient,
    extend_assignment,
    grant_retake,
    publish_assignment,
    release_answers,
    update_draft_assignment,
)
from apps.classes.models import EnglishClass, EnglishMembership, SchoolMembership
from apps.content.editor_services import archive_exam, clone_version, create_draft_version, merge_questions_into_new_exam, update_exam_title
from apps.content.folder_services import (
    create_folder,
    delete_folder,
    export_exam_version_xlsx_bytes,
    export_folder_zip_bytes,
    get_folder_breadcrumbs,
    get_folder_path_map,
    move_exam,
    move_folder,
    rename_folder,
    sanitize_filename,
)
from apps.content.models import Asset, Course, CourseExercise, Exam, ExamFolder, ExamVersion, Question, Tag
from apps.content.services import LEVELS, RUBRICS, publish_version
from apps.reporting.models import RankingAssignment, RankingPeriod

from .owner_views import owner_context, parse_local_dt, pending_grading_condition


def _quick_assign_context(user):
    game_questions = Question.objects.filter(version_id=OuterRef("pk"), type="SINGLE_CHOICE").exclude(pirate_game=False)
    versions = (
        ExamVersion.objects.filter(exam__created_by=user, exam__archived_at__isnull=True, status=ExamVersion.Status.PUBLISHED)
        .select_related("exam")
        .annotate(has_game_questions=Exists(game_questions), question_count=Count("questions"))
        .order_by("exam__title", "-number")
    )
    now = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)

    target_data = build_assign_target_rows(owner=user)
    # Lazy optimization: only load initial 25 versions; remaining items load on scroll/search
    preview_versions = list(versions[:26])
    has_more_versions = len(preview_versions) > 25
    preview_versions = preview_versions[:25]
    assignments = (
        Assignment.objects.filter(
            version__in=preview_versions,
            version__exam__created_by=user,
        )
        .exclude(status="CANCELLED")
        .prefetch_related("assignmentclass_set", "recipients")
    )
    assigned_by_version = {}
    for a in assignments:
        vid = str(a.version_id)
        if vid not in assigned_by_version:
            assigned_by_version[vid] = {"class_ids": set(), "student_ids": set()}
        for ac in a.assignmentclass_set.all():
            assigned_by_version[vid]["class_ids"].add(str(ac.english_class_id))
        for r in a.recipients.all():
            assigned_by_version[vid]["student_ids"].add(str(r.student_id))

    assigned_by_version_json = json.dumps({
        vid: {
            "class_ids": list(data["class_ids"]),
            "student_ids": list(data["student_ids"]),
        }
        for vid, data in assigned_by_version.items()
    })

    return {
        "quick_versions": versions,
        "quick_versions_preview": preview_versions,
        "quick_versions_has_more": has_more_versions,
        "classes": target_data["class_rows"],
        "quick_courses": target_data["course_rows"],
        "quick_students": target_data["student_rows"],
        "quick_class_rows": target_data["class_rows"],
        "quick_course_rows": target_data["course_rows"],
        "quick_student_rows": target_data["student_rows"],
        "assigned_by_version_json": assigned_by_version_json,
        "default_due": now + timedelta(days=7),
        "missing_pirate_assets": missing_game_assets(),
    }


def _quick_assign(request):
    import random
    import uuid

    try:
        ordered_ids = list(dict.fromkeys(uuid.UUID(value) for value in request.POST.getlist("version_ids")))
    except (ValueError, TypeError):
        raise ValidationError("Danh sách bài tập không hợp lệ.")
    if not ordered_ids:
        raise ValidationError("Hãy chọn ít nhất một bài tập.")
    versions = list(_quick_assign_context(request.user)["quick_versions"].filter(pk__in=ordered_ids))
    if len(versions) != len(ordered_ids):
        raise ValidationError("Một bài tập không tồn tại hoặc chưa được phát hành.")
    ver_by_id = {v.id: v for v in versions}
    ordered_versions = [ver_by_id[vid] for vid in ordered_ids]

    due_at = parse_local_dt(request.POST.get("due_at"))
    now = timezone.now()
    if not due_at or due_at <= now:
        raise ValidationError("Hạn nộp phải sau thời điểm hiện tại.")
    mode = request.POST.get("mode", "PRACTICE")
    if mode not in ("PRACTICE", "EXAM"):
        raise ValidationError("Chế độ bài phải là luyện tập hoặc kiểm tra.")
    game = False
    instant_feedback = True
    max_attempts = request.POST.get("max_attempts", "1")
    time_limit_minutes = (request.POST.get("time_limit_minutes") or "60").strip() or "60"
    merge_assign = request.POST.get("merge_assign") == "1"
    if game and not any(version.has_game_questions for version in ordered_versions):
        raise ValidationError("Các bài đã chọn không có câu hỏi phù hợp với bắn thuyền.")
    try:
        class_ids = {uuid.UUID(value) for value in request.POST.getlist("class_ids")}
        course_ids = {uuid.UUID(value) for value in request.POST.getlist("course_ids")}
        student_ids = {uuid.UUID(value) for value in request.POST.getlist("student_ids")}
    except (ValueError, TypeError):
        raise ValidationError("Danh sách người nhận không hợp lệ.")
    courses = Course.objects.filter(created_by=request.user, pk__in=course_ids)
    if courses.count() != len(course_ids):
        raise ValidationError("Có khóa học không tồn tại.")
    class_ids.update(EnglishClass.objects.filter(courses__in=courses, archived_at__isnull=True).values_list("id", flat=True))
    if not class_ids and not student_ids:
        raise ValidationError("Hãy chọn lớp, khóa học có lớp, hoặc học sinh.")
    if not EnglishMembership.objects.filter(english_class_id__in=class_ids, end_at__isnull=True, student__role="STUDENT", student__status="ACTIVE").exists() and not student_ids:
        raise ValidationError("Các lớp đã chọn chưa có học sinh đang hoạt động.")

    if merge_assign:
        if len(ordered_versions) < 2:
            raise ValidationError("Cần chọn ít nhất 2 đề để giao đề gộp.")
        selected_q_ids = []
        for version in ordered_versions:
            q_ids = list(version.questions.order_by("position").values_list("id", flat=True))
            q_id_set = set(q_ids)
            raw_picked = (request.POST.get(f"merge_picked_{version.id}") or "").strip()
            picked_ids = []
            if raw_picked:
                seen_picked = set()
                for token in raw_picked.split(","):
                    token = token.strip()
                    if not token:
                        continue
                    try:
                        pid = uuid.UUID(token)
                    except ValueError as exc:
                        raise ValidationError(f"Danh sách câu chọn thủ công của đề {version.exam.title} không hợp lệ.") from exc
                    if pid in q_id_set and pid not in seen_picked:
                        seen_picked.add(pid)
                        picked_ids.append(pid)
            raw_cnt = (request.POST.get(f"merge_count_{version.id}") or "").strip()
            if raw_cnt == "":
                cnt = len(q_ids)
            else:
                try:
                    cnt = int(raw_cnt)
                except ValueError as exc:
                    raise ValidationError(f"Số câu gộp của đề {version.exam.title} không hợp lệ.") from exc
            if len(picked_ids) > cnt:
                cnt = len(picked_ids)
            if not 0 <= cnt <= len(q_ids):
                raise ValidationError(f"Số câu của đề {version.exam.title} phải từ 0 đến {len(q_ids)}.")
            chosen = list(picked_ids)
            need = cnt - len(chosen)
            if need > 0:
                picked_set = set(chosen)
                remaining = [qid for qid in q_ids if qid not in picked_set]
                chosen.extend(random.sample(remaining, need))
            selected_q_ids.extend(chosen)
        if not 1 <= len(selected_q_ids) <= 100:
            raise ValidationError("Tổng số câu của đề gộp phải từ 1 đến 100 câu.")
        merge_title = (request.POST.get("merge_title") or "").strip() or ("Gộp: " + " + ".join(v.exam.title for v in ordered_versions))[:200]
        with transaction.atomic():
            merged_version = merge_questions_into_new_exam(request.user, merge_title, selected_q_ids)
            merged_version.status = ExamVersion.Status.PUBLISHED
            merged_version.published_at = now
            merged_version.save(update_fields=["status", "published_at"])
            has_game = merged_version.questions.filter(type="SINGLE_CHOICE").exclude(pirate_game=False).exists()
            assignment = create_draft_assignment(
                request.user,
                merged_version.id,
                merged_version.exam.title,
                list(class_ids),
                now,
                due_at,
                request.POST.get("late_policy", "BLOCK"),
                mode=mode,
                game_feedback_enabled=game and has_game,
                allow_individuals=bool(student_ids),
                instant_feedback=True,
                time_limit_minutes=time_limit_minutes,
            )
            assign_targets_with_schedule(
                request.user,
                [assignment.id],
                list(class_ids),
                list(student_ids),
                due_at,
                max_attempts=max_attempts,
                mode=mode,
                instant_feedback=True,
                time_limit_minutes=time_limit_minutes,
            )
        msg = f"Đã gộp và giao đề {merged_version.exam.title} ({len(selected_q_ids)} câu)."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "message": msg, "redirect_url": reverse("owner_assignments")})
        messages.success(request, msg)
        return redirect("owner_assignments")

    with transaction.atomic():
        for version in ordered_versions:
            assignment = create_draft_assignment(request.user, version.id, version.exam.title, list(class_ids), now, due_at, request.POST.get("late_policy", "BLOCK"), mode=mode, game_feedback_enabled=False, allow_individuals=bool(student_ids), instant_feedback=True, time_limit_minutes=time_limit_minutes)
            assign_targets_with_schedule(request.user, [assignment.id], list(class_ids), list(student_ids), due_at, max_attempts=max_attempts, mode=mode, instant_feedback=True, time_limit_minutes=time_limit_minutes)
    msg = f"Đã giao {len(ordered_versions)} bài tập."
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "message": msg, "redirect_url": reverse("owner_assignments")})
    messages.success(request, msg)
    return redirect("owner_assignments")


def _version_publish_issues(version):
    issues = []
    questions = list(version.questions.prefetch_related("options", "answer_keys", "criteria", "question_tags__tag", "passage__audio_asset").order_by("position"))
    if not questions:
        issues.append("Đề chưa có câu hỏi nào.")
    for q in questions:
        if q.skill == "LISTENING" and (
            not q.passage
            or (
                not (q.passage.audio_asset and q.passage.audio_asset.status == Asset.Status.READY)
                and not (q.passage.transcript or "").strip()
            )
        ):
            issues.append(f"Câu {q.position} (Listening) chưa gắn file nghe hoặc văn bản bài nghe.")
        if not any(t.tag.kind == Tag.Kind.TOPIC and t.tag.skill == q.skill and not t.tag.archived_at for t in q.question_tags.all()):
            issues.append(f"Câu {q.position} chưa có TOPIC tag đúng kỹ năng.")
        if q.type in ("SINGLE_CHOICE", "MULTIPLE_CHOICE"):
            opts = q.options.count()
            ans = q.answer_keys.count()
            if not 2 <= opts <= 6 or (ans != 1 if q.type == "SINGLE_CHOICE" else ans < 2):
                issues.append(f"Câu {q.position} thiếu lựa chọn hoặc đáp án đúng.")
        elif q.type == "MATCH_IMAGE":
            if not 2 <= q.match_images.count() <= 6 or q.match_words.count() != q.match_images.count():
                issues.append(f"Câu {q.position} cần từ 2 đến 6 cặp tranh và từ.")
        elif q.type == "STRESS_CHOICE":
            if not 2 <= q.options.count() <= 10 or q.answer_keys.count() != 1:
                issues.append(f"Câu {q.position} cần 2 đến 10 âm tiết và một trọng âm đúng.")
        elif q.type == "WORD_ORDER":
            if not 2 <= q.options.count() <= 20:
                issues.append(f"Câu {q.position} cần 2 đến 20 ô từ.")
        elif q.type in ("SENTENCE_TRANSFORM", "WORD_FORM"):
            if q.options.count() != 1 or not q.options.first().content.strip():
                issues.append(f"Câu {q.position} cần một câu trả lời chuẩn của giáo viên.")
        elif q.criteria.count() != 4:
            issues.append(f"Câu {q.position} cần đủ 4 tiêu chí chấm.")
    return issues


def _exams_redirect_url(folder_id=None, view_mode=None, sort=None, q=None, status_filter=None):
    params = {}
    if folder_id:
        params["folder"] = str(folder_id)
    if view_mode and view_mode != "grid":
        params["view"] = view_mode
    if sort and sort != "updated_desc":
        params["sort"] = sort
    if q:
        params["q"] = q
    if status_filter:
        params["status"] = status_filter
    base = reverse("owner_exams")
    return f"{base}?{urlencode(params)}" if params else base


def _attachment_headers(filename):
    ascii_fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in filename) or "download"
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(filename)}'


@never_cache
@owner_ui_required
def exams(request):
    valid_sorts = {"updated_desc", "created_desc", "created_asc", "name_asc", "name_desc", "questions_desc"}
    valid_statuses = {"", "PUBLISHED", "DRAFT"}

    if request.method == "POST":
        action = request.POST.get("action")
        current_folder_param = (request.POST.get("current_folder_id") or request.GET.get("folder") or "").strip() or None
        view_param = request.POST.get("view") or request.GET.get("view") or "grid"
        sort_param = request.POST.get("sort") or request.GET.get("sort") or "updated_desc"
        q_param = (request.POST.get("q") or request.GET.get("q") or "").strip()
        status_param = request.POST.get("status") or request.GET.get("status") or ""
        try:
            if action == "quick_assign":
                return _quick_assign(request)
            if action == "create_exam":
                title = (request.POST.get("title") or "").strip()
                if not 1 <= len(title) <= 200:
                    raise ValidationError("Tên đề phải từ 1..200 ký tự.")
                folder_id = (request.POST.get("folder_id") or "").strip() or None
                target_folder = None
                if folder_id:
                    target_folder = ExamFolder.objects.filter(
                        pk=folder_id, created_by=request.user, archived_at__isnull=True
                    ).first()
                exam = Exam.objects.create(title=title, created_by=request.user, folder=target_folder)
                version = ExamVersion.objects.create(exam=exam, number=1)
                messages.success(request, f"Đã tạo đề {exam.title}.")
                return redirect("owner_version_editor", exam_id=exam.id, version_id=version.id)
            if action == "create_folder":
                folder = create_folder(
                    request.user,
                    request.POST.get("name"),
                    parent_id=(request.POST.get("parent_id") or "").strip() or None,
                )
                messages.success(request, f"Đã tạo thư mục {folder.name}.")
                return redirect(_exams_redirect_url(current_folder_param, view_param, sort_param, q_param, status_param))
            if action == "rename_folder":
                folder = rename_folder(request.user, request.POST.get("folder_id"), request.POST.get("name"))
                messages.success(request, f"Đã đổi tên thư mục thành {folder.name}.")
                return redirect(_exams_redirect_url(current_folder_param, view_param, sort_param, q_param, status_param))
            if action == "delete_folder":
                deleted_id = (request.POST.get("folder_id") or "").strip()
                parent_id = delete_folder(request.user, deleted_id)
                messages.success(request, "Đã xóa thư mục. Các đề bên trong đã được chuyển ra thư mục cha.")
                next_folder = str(parent_id) if (current_folder_param and current_folder_param == deleted_id and parent_id) else (
                    None if current_folder_param == deleted_id else current_folder_param
                )
                return redirect(_exams_redirect_url(next_folder, view_param, sort_param, q_param, status_param))
            if action == "move_item":
                item_type = request.POST.get("item_type")
                item_id = request.POST.get("item_id")
                target_folder_id = (request.POST.get("target_folder_id") or "").strip() or None
                if item_type == "folder":
                    moved, dest = move_folder(request.user, item_id, target_folder_id)
                    dest_label = dest.name if dest else "Thư mục gốc"
                    messages.success(request, f"Đã chuyển thư mục {moved.name} vào {dest_label}.")
                else:
                    moved, dest = move_exam(request.user, item_id, target_folder_id)
                    dest_label = dest.name if dest else "Thư mục gốc"
                    messages.success(request, f"Đã chuyển đề {moved.title} vào {dest_label}.")
                return redirect(_exams_redirect_url(current_folder_param, view_param, sort_param, q_param, status_param))
            if action == "clone_version":
                v = clone_version(request.user, request.POST.get("version_id"))
                messages.success(request, f"Đã tạo bản sửa nháp v{v.number}.")
                return redirect("owner_version_editor", exam_id=v.exam_id, version_id=v.id)
            if action == "new_version":
                v = create_draft_version(request.user, request.POST.get("exam_id"))
                return redirect("owner_version_editor", exam_id=v.exam_id, version_id=v.id)
            if action == "archive_exam":
                archive_exam(request.user, request.POST.get("exam_id"))
                messages.success(request, "Đã lưu trữ đề.")
                return redirect(_exams_redirect_url(current_folder_param, view_param, sort_param, q_param, status_param))
        except ValidationError as exc:
            if request.POST.get("action") == "quick_assign" and request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)
            messages.error(request, "; ".join(exc.messages))

    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "updated_desc")
    if sort not in valid_sorts:
        sort = "updated_desc"
    status_filter = request.GET.get("status", "")
    if status_filter not in valid_statuses:
        status_filter = ""
    view_mode = "list" if request.GET.get("view") == "list" else "grid"

    current_folder = None
    raw_folder = (request.GET.get("folder") or "").strip()
    if raw_folder:
        try:
            current_folder = ExamFolder.objects.get(
                pk=raw_folder, created_by=request.user, archived_at__isnull=True
            )
        except (ExamFolder.DoesNotExist, ValueError):
            return redirect(_exams_redirect_url(None, view_mode, sort, q, status_filter))

    breadcrumbs = get_folder_breadcrumbs(current_folder)
    path_map, all_folders = get_folder_path_map(request.user)

    folder_qs = ExamFolder.objects.filter(created_by=request.user, archived_at__isnull=True).annotate(
        exam_count=Count("exams", filter=Q(exams__archived_at__isnull=True), distinct=True),
        subfolder_count=Count("children", filter=Q(children__archived_at__isnull=True), distinct=True),
    )

    latest_ver_qs = ExamVersion.objects.filter(exam_id=OuterRef("pk")).order_by("-number")
    latest_qcount_qs = (
        ExamVersion.objects.filter(exam_id=OuterRef("pk"))
        .annotate(qc=Count("questions"))
        .order_by("-number")
        .values("qc")[:1]
    )
    exam_qs = Exam.objects.filter(created_by=request.user, archived_at__isnull=True).annotate(
        latest_status=Subquery(latest_ver_qs.values("status")[:1]),
        latest_question_count=Coalesce(Subquery(latest_qcount_qs, output_field=IntegerField()), 0),
    )

    if q:
        folder_qs = folder_qs.filter(name__icontains=q)
        exam_qs = exam_qs.filter(title__icontains=q)
    else:
        folder_qs = folder_qs.filter(parent=current_folder)
        exam_qs = exam_qs.filter(folder=current_folder)

    if status_filter:
        exam_qs = exam_qs.filter(latest_status=status_filter)

    if sort == "created_desc":
        folder_qs = folder_qs.order_by("-created_at", "name")
        exam_qs = exam_qs.order_by("-created_at", "title")
    elif sort == "created_asc":
        folder_qs = folder_qs.order_by("created_at", "name")
        exam_qs = exam_qs.order_by("created_at", "title")
    elif sort == "name_asc":
        folder_qs = folder_qs.order_by(Lower("name"), "id")
        exam_qs = exam_qs.order_by(Lower("title"), "id")
    elif sort == "name_desc":
        folder_qs = folder_qs.order_by(Lower("name").desc(), "id")
        exam_qs = exam_qs.order_by(Lower("title").desc(), "id")
    elif sort == "questions_desc":
        folder_qs = folder_qs.order_by("-exam_count", Lower("name"))
        exam_qs = exam_qs.order_by("-latest_question_count", "-updated_at")
    else:
        folder_qs = folder_qs.order_by("-updated_at", Lower("name"))
        exam_qs = exam_qs.order_by("-updated_at", Lower("title"))

    folder_rows = []
    for f in folder_qs:
        parent_path = path_map.get(f.parent_id, "Kho đề bài") if f.parent_id else "Kho đề bài"
        folder_rows.append({
            "folder": f,
            "exam_count": f.exam_count,
            "subfolder_count": f.subfolder_count,
            "total_items": f.exam_count + f.subfolder_count,
            "path_label": parent_path,
        })

    paginator = Paginator(exam_qs, 24)
    page_number = request.GET.get("page", 1)
    exam_page = paginator.get_page(page_number)

    page_exam_ids = [e.id for e in exam_page.object_list]
    game_q = Question.objects.filter(version_id=OuterRef("pk"), type="SINGLE_CHOICE").exclude(pirate_game=False)
    versions_qs = ExamVersion.objects.annotate(
        question_count=Count("questions"),
        has_game_questions=Exists(game_q)
    ).order_by("-number")

    page_exams = {
        e.id: e for e in Exam.objects.filter(id__in=page_exam_ids).prefetch_related(
            Prefetch("versions", queryset=versions_qs)
        )
    }

    rows = []
    for exam_stub in exam_page.object_list:
        exam = page_exams.get(exam_stub.id, exam_stub)
        versions = []
        for v in exam.versions.all():
            versions.append({
                "version": v,
                "question_count": v.question_count,
                "has_game_questions": v.has_game_questions,
            })
        exam_path = path_map.get(exam.folder_id, "Kho đề bài") if exam.folder_id else "Kho đề bài"
        rows.append({
            "exam": exam,
            "latest": versions[0] if versions else None,
            "versions": versions,
            "path_label": exam_path,
        })

    return render(
        request,
        "owner/exams.html",
        owner_context(
            "exams",
            q=q,
            sort=sort,
            status_filter=status_filter,
            view_mode=view_mode,
            current_folder=current_folder,
            breadcrumbs=breadcrumbs,
            folder_rows=folder_rows,
            exam_rows=rows,
            all_folders=all_folders,
            exam_page=exam_page,
            paginator=paginator,
            **_quick_assign_context(request.user),
        ),
    )


@never_cache
@owner_ui_required
@require_POST
def exam_drive_move(request):
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Dữ liệu yêu cầu không hợp lệ."}, status=400)

    item_type = payload.get("item_type")
    item_id = payload.get("item_id")
    target_folder_id = payload.get("target_folder_id") or None

    try:
        if item_type == "exam":
            exam, dest = move_exam(request.user, item_id, target_folder_id)
            dest_label = dest.name if dest else "Kho đề bài"
            msg = f"Đã chuyển đề \"{exam.title}\" vào {dest_label}."
        elif item_type == "folder":
            folder, dest = move_folder(request.user, item_id, target_folder_id)
            dest_label = dest.name if dest else "Kho đề bài"
            msg = f"Đã chuyển thư mục \"{folder.name}\" vào {dest_label}."
        else:
            return JsonResponse({"ok": False, "error": "Loại mục cần chuyển không hợp lệ."}, status=400)
    except ValidationError as exc:
        return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)

    return JsonResponse({
        "ok": True,
        "message": msg,
        "target_folder_id": str(dest.id) if dest else "",
    })


@never_cache
@owner_ui_required
@require_GET
def exam_folder_download(request, folder_id):
    try:
        zip_bytes, filename = export_folder_zip_bytes(request.user, folder_id)
    except ExamFolder.DoesNotExist as exc:
        raise Http404("Thư mục không tồn tại.") from exc
    response = HttpResponse(zip_bytes, content_type="application/zip")
    response["Content-Disposition"] = _attachment_headers(filename)
    return response


@never_cache
@owner_ui_required
@require_GET
def exam_download(request, exam_id):
    exam = get_object_or_404(Exam.objects.prefetch_related("versions"), pk=exam_id, created_by=request.user, archived_at__isnull=True)
    versions = list(exam.versions.all())
    non_archived = [v for v in versions if v.status != ExamVersion.Status.ARCHIVED]
    pool = non_archived or versions
    version = max(pool, key=lambda v: v.number) if pool else None
    xlsx_bytes = export_exam_version_xlsx_bytes(version)
    filename = f"{sanitize_filename(exam.title, 'de-thi')}.xlsx"
    response = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = _attachment_headers(filename)
    return response


@never_cache
@owner_ui_required
def exam_import(request):
    existing_exams = Exam.objects.filter(created_by=request.user, archived_at__isnull=True).order_by("title")
    return render(request, "owner/exam_import.html", owner_context("exams", existing_exams=existing_exams))


@never_cache
@owner_ui_required
def exam_merge(request):
    import uuid
    versions = list(
        ExamVersion.objects.filter(exam__created_by=request.user, exam__archived_at__isnull=True)
        .exclude(status=ExamVersion.Status.ARCHIVED)
        .select_related("exam")
        .annotate(question_count=Count("questions"))
        .filter(question_count__gt=0)
        .order_by("exam__title", "-number")
    )
    by_id = {str(v.id): v for v in versions}

    def pick_version(raw):
        try:
            return by_id.get(str(uuid.UUID(raw))) if raw else None
        except (ValueError, TypeError):
            return None

    src = request.POST if request.method == "POST" else request.GET
    ver_a = pick_version(src.get("a"))
    ver_b = pick_version(src.get("b"))

    if request.method == "POST":
        try:
            merged = merge_questions_into_new_exam(request.user, request.POST.get("title"), request.POST.getlist("question_ids"))
            messages.success(request, f"Đã tạo đề gộp {merged.exam.title} với {merged.questions.count()} câu hỏi.")
            return redirect("owner_version_editor", exam_id=merged.exam_id, version_id=merged.id)
        except ValidationError as exc:
            if request.POST.get("action") == "quick_assign" and request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)
            messages.error(request, "; ".join(exc.messages))

    sides = []
    for key, label, ver in (("a", "Đề 1", ver_a), ("b", "Đề 2", ver_b)):
        qs = list(ver.questions.order_by("position")) if ver else []
        sides.append({"key": key, "label": label, "version": ver, "questions": qs})

    default_title = ""
    if ver_a and ver_b:
        default_title = f"Gộp: {ver_a.exam.title} + {ver_b.exam.title}"[:200]
    elif ver_a:
        default_title = f"Gộp: {ver_a.exam.title}"[:200]
    elif ver_b:
        default_title = f"Gộp: {ver_b.exam.title}"[:200]

    return render(
        request,
        "owner/exam_merge.html",
        owner_context(
            "exams",
            versions=versions,
            ver_a=ver_a,
            ver_b=ver_b,
            sides=sides,
            default_title=request.POST.get("title") or default_title,
        ),
    )


@never_cache
@owner_ui_required
def version_editor(request, exam_id, version_id):
    version = get_object_or_404(ExamVersion.objects.select_related("exam"), pk=version_id, exam_id=exam_id, exam__created_by=request.user)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "rename_exam":
                update_exam_title(request.user, version.exam_id, request.POST.get("title"))
                messages.success(request, "Đã đổi tên đề.")
            elif action == "publish_version":
                publish_version(version.id, int(request.POST.get("expected_revision", version.revision)))
                messages.success(request, f"Đã tạo đề và lưu toàn bộ file nghe cho phiên bản v{version.number}.")
            elif action == "generate_audio":
                from apps.content.tts_service import generate_version_audio
                count = generate_version_audio(version, owner=request.user)
                messages.success(request, f"Đã tạo và lưu {count} file nghe vào cơ sở dữ liệu.")
            elif action == "clone_version":
                new_v = clone_version(request.user, version.id)
                messages.success(request, f"Đã tạo bản sửa nháp v{new_v.number}.")
                return redirect("owner_version_editor", exam_id=exam_id, version_id=new_v.id)
        except (ValidationError, ValueError) as exc:
            msg = "; ".join(exc.messages) if isinstance(exc, ValidationError) else "Dữ liệu không hợp lệ."
            messages.error(request, msg)
        return redirect("owner_version_editor", exam_id=exam_id, version_id=version_id)

    questions = list(version.questions.prefetch_related("options", "answer_keys", "criteria", "question_tags__tag", "passage").order_by("position"))
    total_points = sum((q.max_points for q in questions), 0)
    skills_present = sorted({q.skill for q in questions})
    passages = list(version.passages.select_related("audio_asset").order_by("ref"))
    pending_audio_count = sum(
        1 for p in passages
        if (p.transcript or "").strip()
        and not (p.audio_asset_id and p.audio_asset.status == Asset.Status.READY and p.audio_asset.audio_blob)
    )
    assets = list(Asset.objects.filter(uploaded_by=request.user, purpose=Asset.Purpose.PROMPT_AUDIO, status=Asset.Status.READY).order_by("-created_at")[:200])
    topic_tags = list(Tag.objects.filter(kind=Tag.Kind.TOPIC, archived_at__isnull=True).order_by("skill", "name"))
    error_tags = list(Tag.objects.filter(kind=Tag.Kind.ERROR, archived_at__isnull=True).order_by("skill", "name"))
    course_id = request.GET.get("course_id")
    linked_course = Course.objects.filter(pk=course_id, created_by=request.user).first() if course_id else None
    if not linked_course:
        ce = CourseExercise.objects.select_related("course").filter(assignment__version=version, course__created_by=request.user).first()
        linked_course = ce.course if ce else None

    editor_payload = {
        "version_id": str(version.id),
        "status": version.status,
        "revision": version.revision,
        "passages": [
            {
                "id": str(p.id),
                "ref": p.ref,
                "text_body": p.text_body,
                "audio_asset_id": str(p.audio_asset_id) if p.audio_asset_id else "",
                "audio_asset_name": p.audio_asset.original_name if p.audio_asset else "",
                "transcript": p.transcript,
            }
            for p in passages
        ],
        "audio_assets": [
            {
                "id": str(a.id),
                "name": a.original_name,
                "mime": a.detected_mime,
            }
            for a in assets
        ],
        "questions": [
            {
                "id": str(q.id),
                "position": q.position,
                "type": q.type,
                "pirate_game": q.pirate_game,
                "skill": q.skill,
                "difficulty": q.difficulty,
                "prompt": q.prompt,
                "max_points": str(q.max_points),
                "passage_id": str(q.passage_id) if q.passage_id else "",
                "explanation": q.explanation,
                "options": [{"key": o.key, "content": o.content, "is_correct": o.id in {ak.option_id for ak in q.answer_keys.all()}} for o in q.options.all()],
                "match_pairs": [{"image_asset_id": str(image.image_asset_id), "word": image.answer_key.word.text} for image in q.match_images.select_related("answer_key__word").all()] if q.type == "MATCH_IMAGE" else [],
                "criteria": [{"key": c.key, "label": c.label, "level_descriptions": c.level_descriptions} for c in q.criteria.all()],
                "topic_tags": [qt.tag.name for qt in q.question_tags.all() if qt.tag.kind == Tag.Kind.TOPIC],
                "error_tags": [qt.tag.name for qt in q.question_tags.all() if qt.tag.kind == Tag.Kind.ERROR],
            }
            for q in questions
        ],
        "default_rubrics": RUBRICS,
        "default_levels": LEVELS,
    }
    return render(
        request,
        "owner/version_editor.html",
        owner_context(
            "exams",
            exam=version.exam,
            version=version,
            linked_course=linked_course,
            questions=questions,
            total_points=total_points,
            skills_present=skills_present,
            passages=passages,
            pending_audio_count=pending_audio_count,
            assets=assets,
            topic_tags=topic_tags,
            error_tags=error_tags,
            publish_issues=_version_publish_issues(version),
            editor_json=json.dumps(editor_payload, ensure_ascii=False),
        ),
    )


@never_cache
@owner_ui_required
def version_preview(request, exam_id, version_id):
    version = get_object_or_404(ExamVersion.objects.select_related("exam"), pk=version_id, exam_id=exam_id, exam__created_by=request.user)
    back_url = reverse("owner_version_editor", args=[version.exam_id, version.id])
    next_param = (request.GET.get("next") or "").strip()
    if next_param.startswith("/teacher/") and not next_param.startswith("//"):
        back_url = next_param
    return render(request, "owner/version_preview.html", owner_context("exams", exam=version.exam, version=version, back_url=back_url))


@never_cache
@owner_ui_required
def assignments(request):
    if request.method == "POST" and request.POST.get("action") == "quick_assign":
        try:
            return _quick_assign(request)
        except ValidationError as exc:
            if request.POST.get("action") == "quick_assign" and request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)
            messages.error(request, "; ".join(exc.messages))
    status_filter = request.GET.get("status", "")
    overdue = request.GET.get("overdue") == "1"
    now = timezone.now()
    qs = Assignment.objects.filter(version__exam__created_by=request.user).select_related("version__exam").order_by("-created_at")
    if status_filter in ("DRAFT", "PUBLISHED", "CANCELLED"):
        qs = qs.filter(status=status_filter)
    if overdue:
        overdue_ids = AssignmentRecipient.objects.filter(
            state="ASSIGNED", assignment__status="PUBLISHED", assignment__due_at__lt=now
        ).filter(Q(current_attempt__isnull=True) | Q(current_attempt__status="IN_PROGRESS")).values("assignment_id")
        qs = qs.filter(pk__in=overdue_ids)
    paginator = Paginator(qs, 20)
    assignment_page = paginator.get_page(request.GET.get("page", 1))
    rows = []
    for a in assignment_page.object_list:
        rows.append({
            "assignment": a,
            "recipient_count": a.recipients.count(),
            "submitted_count": a.recipients.filter(current_attempt__status__in=("SUBMITTED", "GRADED")).count(),
        })
    return render(
        request,
        "owner/assignments.html",
        owner_context(
            "assignments",
            rows=rows,
            status_filter=status_filter,
            overdue=overdue,
            assignment_page=assignment_page,
            paginator=paginator,
            **_quick_assign_context(request.user),
        ),
    )


@never_cache
@owner_ui_required
def assignment_new(request):
    if request.method == "POST":
        try:
            opens_at = parse_local_dt(request.POST.get("opens_at"))
            due_at = parse_local_dt(request.POST.get("due_at"))
            late_policy = request.POST.get("late_policy", "ALLOW")
            late_until = parse_local_dt(request.POST.get("late_until")) if late_policy == "ALLOW" else due_at
            instant_feedback = request.POST.get("instant_feedback") == "on"
            class_ids = set(request.POST.getlist("class_ids"))
            course_ids = set(request.POST.getlist("course_ids"))
            student_ids = set(request.POST.getlist("student_ids"))
            if course_ids:
                courses = Course.objects.filter(created_by=request.user, pk__in=course_ids)
                class_ids.update(str(cid) for cid in EnglishClass.objects.filter(courses__in=courses, archived_at__isnull=True).values_list("id", flat=True))
            if not class_ids and not student_ids:
                raise ValidationError("Cần chọn ít nhất một lớp tiếng Anh, khóa học hoặc học sinh.")
            mode = request.POST.get("mode", "PRACTICE")
            time_limit_minutes = (request.POST.get("time_limit_minutes") or "60").strip() or "60"
            a = create_draft_assignment(
                request.user,
                request.POST.get("version_id"),
                request.POST.get("title"),
                list(class_ids),
                opens_at,
                due_at,
                late_policy,
                late_until,
                mode=mode,
                game_feedback_enabled=False,
                allow_individuals=bool(student_ids),
                instant_feedback=True,
                time_limit_minutes=time_limit_minutes,
            )
            if student_ids or class_ids:
                assign_targets_with_schedule(request.user, [a.id], list(class_ids), list(student_ids), due_at, max_attempts=request.POST.get("max_attempts", "1"), mode=mode, instant_feedback=True, time_limit_minutes=time_limit_minutes)
            messages.success(request, f"Đã tạo bài giao nháp {a.title} ({a.code}).")
            return redirect("owner_assignment_detail", assignment_id=a.id)
        except ValidationError as exc:
            if request.POST.get("action") == "quick_assign" and request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)
            messages.error(request, "; ".join(exc.messages))

    versions = ExamVersion.objects.select_related("exam").filter(exam__created_by=request.user, status=ExamVersion.Status.PUBLISHED).order_by("exam__title", "-number")
    classes = list(EnglishClass.objects.filter(archived_at__isnull=True).order_by("-school_year", "name"))
    school_member_ids = set(SchoolMembership.objects.filter(end_at__isnull=True).values_list("student_id", flat=True))
    class_members = {}
    for m in EnglishMembership.objects.filter(english_class__in=classes, end_at__isnull=True, student__status="ACTIVE"):
        class_members.setdefault(str(m.english_class_id), []).append({"id": str(m.student_id), "no_school": m.student_id not in school_member_ids})
    courses = list(Course.objects.filter(created_by=request.user, is_published=True).order_by("name"))
    students = list(User.objects.filter(role=User.Role.STUDENT, status="ACTIVE").order_by("display_name"))
    target_data = build_assign_target_rows(owner=request.user)
    published_versions = list(versions[:50])
    assignments = (
        Assignment.objects.filter(
            version__in=published_versions,
            version__exam__created_by=request.user,
        )
        .exclude(status="CANCELLED")
        .prefetch_related("assignmentclass_set", "recipients")
    )
    assigned_by_version = {}
    for a in assignments:
        vid = str(a.version_id)
        if vid not in assigned_by_version:
            assigned_by_version[vid] = {"class_ids": set(), "student_ids": set()}
        for ac in a.assignmentclass_set.all():
            assigned_by_version[vid]["class_ids"].add(str(ac.english_class_id))
        for r in a.recipients.all():
            assigned_by_version[vid]["student_ids"].add(str(r.student_id))

    assigned_by_version_json = json.dumps({
        vid: {
            "class_ids": list(data["class_ids"]),
            "student_ids": list(data["student_ids"]),
        }
        for vid, data in assigned_by_version.items()
    })

    now_local = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
    return render(
        request,
        "owner/assignment_new.html",
        owner_context(
            "assignments",
            versions=versions,
            classes=classes,
            courses=courses,
            students=students,
            class_rows=target_data["class_rows"],
            course_rows=target_data["course_rows"],
            student_rows=target_data["student_rows"],
            assigned_by_version_json=assigned_by_version_json,
            class_members_json=json.dumps(class_members),
            default_opens=now_local,
            default_due=now_local + timedelta(days=3),
            default_late=now_local + timedelta(days=10),
            missing_pirate_assets=missing_game_assets(),
        ),
    )


def build_assign_target_rows(assignment=None, course=None, owner=None):
    """Build sortable class_rows, course_rows and student_rows for assignment/course target modals."""
    classes = list(EnglishClass.objects.filter(archived_at__isnull=True).prefetch_related("courses").order_by("-school_year", "name"))
    active_memberships = list(
        EnglishMembership.objects.filter(
            english_class__in=classes,
            end_at__isnull=True,
            student__role=User.Role.STUDENT,
            student__status=User.Status.ACTIVE,
        ).select_related("english_class")
    )
    count_by_class = {}
    classes_by_student = {}
    for m in active_memberships:
        count_by_class[m.english_class_id] = count_by_class.get(m.english_class_id, 0) + 1
        classes_by_student.setdefault(m.student_id, []).append(m.english_class.name)

    ac_by_class = (
        {ac.english_class_id: ac for ac in AssignmentClass.objects.filter(assignment=assignment)}
        if assignment else {}
    )
    course_class_ids = set(course.english_classes.values_list("id", flat=True)) if course else set()

    class_rows = []
    for c in classes:
        ac = ac_by_class.get(c.id)
        eff_due = (ac.due_at or assignment.due_at) if (ac and assignment) else None
        course_names = ", ".join(sorted(crs.name for crs in c.courses.all()))
        class_rows.append({
            "classroom": c,
            "member_count": count_by_class.get(c.id, 0),
            "is_assigned": ac is not None,
            "is_unlocked": c.id in course_class_ids,
            "due_at": eff_due,
            "due_ts": int(eff_due.timestamp()) if eff_due else 0,
            "max_attempts": ac.max_attempts if ac else None,
            "course_names": course_names,
        })

    course_owner = owner or (assignment.version.exam.created_by if assignment else None)
    course_qs = Course.objects.filter(is_published=True).prefetch_related("english_classes")
    if course_owner:
        course_qs = course_qs.filter(created_by=course_owner)
    course_rows = []
    for crs in course_qs:
        crs_classes = list(crs.english_classes.all())
        is_assigned = bool(crs_classes) and all(ac_by_class.get(cl.id) is not None for cl in crs_classes)
        course_rows.append({
            "course": crs,
            "class_count": len(crs_classes),
            "class_names": ", ".join(sorted(cl.name for cl in crs_classes)),
            "is_assigned": is_assigned,
        })

    students = list(User.objects.filter(role=User.Role.STUDENT, status="ACTIVE").select_related("student_profile").order_by("display_name"))
    rec_by_student = (
        {r.student_id: r for r in assignment.recipients.select_related("current_attempt").all()}
        if assignment else {}
    )
    student_rows = []
    for s in students:
        r = rec_by_student.get(s.id)
        try:
            ref = s.student_profile.student_ref
        except Exception:
            ref = ""
        eff_due = (r.due_at_override or assignment.due_at) if (r and assignment) else None
        attempts_used = r.current_attempt.attempt_no if (r and r.current_attempt_id) else 0
        student_rows.append({
            "student": s,
            "student_ref": ref,
            "class_names": ", ".join(sorted(classes_by_student.get(s.id, []))),
            "recipient": r,
            "is_assigned": r is not None,
            "due_at": eff_due,
            "due_ts": int(eff_due.timestamp()) if eff_due else 0,
            "attempts_used": attempts_used,
            "max_attempts": r.max_attempts if r else None,
        })

    now_local = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
    return {
        "class_rows": class_rows,
        "course_rows": course_rows,
        "student_rows": student_rows,
        "default_due": now_local + timedelta(days=7),
    }


@never_cache
@owner_ui_required
def assignment_detail(request, assignment_id):
    assignment = get_object_or_404(Assignment.objects.select_related("version__exam"), pk=assignment_id, version__exam__created_by=request.user)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "assign_targets":
                due_at = parse_local_dt(request.POST.get("due_at"))
                max_attempts = request.POST.get("max_attempts", "1")
                mode = request.POST.get("mode") or None
                class_ids = set(request.POST.getlist("class_ids"))
                course_ids = set(request.POST.getlist("course_ids"))
                student_ids = set(request.POST.getlist("student_ids"))
                if course_ids:
                    courses = Course.objects.filter(created_by=request.user, pk__in=course_ids)
                    class_ids.update(str(cid) for cid in EnglishClass.objects.filter(courses__in=courses, archived_at__isnull=True).values_list("id", flat=True))
                assign_targets_with_schedule(
                    request.user,
                    [assignment.id],
                    list(class_ids),
                    list(student_ids),
                    due_at,
                    max_attempts=max_attempts,
                    mode=mode,
                    instant_feedback=True,
                    time_limit_minutes=(request.POST.get("time_limit_minutes") or "60").strip() or "60",
                )
                messages.success(request, "Đã giao bài theo thời hạn và số lần làm đã thiết lập.")
            elif action == "publish":
                publish_assignment(request.user, assignment.id, int(request.POST.get("expected_revision", assignment.revision)))
                messages.success(request, "Đã phát hành bài giao và chốt danh sách học sinh.")
            elif action == "update_mode":
                update_draft_assignment(request.user, assignment.id, int(request.POST.get("expected_revision", assignment.revision)), mode=request.POST.get("mode"), game_feedback_enabled=request.POST.get("game_feedback_enabled") == "on")
                messages.success(request, "Đã cập nhật chế độ bài giao.")
            elif action == "extend":
                extend_assignment(
                    request.user,
                    assignment.id,
                    int(request.POST.get("expected_revision", assignment.revision)),
                    parse_local_dt(request.POST.get("due_at")),
                    parse_local_dt(request.POST.get("late_until")),
                    request.POST.get("reason", ""),
                )
                messages.success(request, "Đã gia hạn bài giao.")
            elif action == "cancel":
                cancel_assignment(request.user, assignment.id, int(request.POST.get("expected_revision", assignment.revision)), request.POST.get("reason", ""))
                messages.success(request, "Đã hủy bài giao.")
            elif action == "add_recipients":
                added = add_assignment_recipients(request.user, assignment.id, request.POST.getlist("student_ids"), request.POST.get("reason", ""))
                messages.success(request, f"Đã thêm {len(added)} học sinh vào bài giao.")
            elif action == "exempt":
                exempt_recipient(request.user, request.POST.get("recipient_id"), request.POST.get("reason", ""))
                messages.success(request, "Đã miễn bài cho học sinh.")
            elif action == "retake":
                grant_retake(request.user, request.POST.get("recipient_id"), request.POST.get("reason", ""))
                messages.success(request, "Đã cấp lượt làm lại.")
            elif action == "release_answers":
                release_answers(request.user, assignment.id, int(request.POST.get("expected_revision", assignment.revision)))
                messages.success(request, "Đã công bố đáp án chuẩn và giải thích.")
        except (ValidationError, ValueError) as exc:
            msg = "; ".join(exc.messages) if isinstance(exc, ValidationError) else "Dữ liệu không hợp lệ."
            messages.error(request, msg)
        return redirect("owner_assignment_detail", assignment_id=assignment.id)

    recipients = list(assignment.recipients.select_related("student__student_profile", "current_attempt").order_by("student__display_name"))
    ranking_warnings = list(RankingPeriod.objects.filter(pk__in=RankingAssignment.objects.filter(assignment=assignment).values("period_id"), status__in=("ACTIVE", "FINAL", "STALE")))
    now = timezone.now()
    can_release_answers = (
        assignment.status == "PUBLISHED"
        and not assignment.answers_released_at
        and assignment.late_until is not None and now >= assignment.late_until
        and not any(r.state == "ASSIGNED" and r.current_attempt and r.current_attempt.status == "SUBMITTED" for r in recipients)
    )
    target_data = build_assign_target_rows(assignment=assignment)
    return render(
        request,
        "owner/assignment_detail.html",
        owner_context(
            "assignments",
            assignment=assignment,
            question_count=assignment.version.questions.count(),
            course_exercises=assignment.course_exercises.select_related('course').filter(course__created_by=request.user),
            recipients=recipients,
            class_rows=target_data["class_rows"],
            course_rows=target_data["course_rows"],
            student_rows=target_data["student_rows"],
            default_due=target_data["default_due"],
            ranking_warnings=ranking_warnings,
            can_release_answers=can_release_answers,
            now=now,
        ),
    )


@never_cache
@owner_ui_required
def grading_queue(request):
    # Ensure any attempt without manual grading questions (all auto-gradable) is marked as GRADED
    Attempt.objects.filter(
        status="SUBMITTED",
        recipient__state="ASSIGNED",
        recipient__current_attempt_id=F("id"),
        recipient__assignment__version__exam__created_by=request.user,
    ).exclude(
        recipient__assignment__version__questions__type__in=['TEXT', 'AUDIO']
    ).update(status="GRADED")

    status_filter = request.GET.get("status", "SUBMITTED")
    if status_filter not in ("SUBMITTED", "GRADED", "ALL"):
        status_filter = "SUBMITTED"
    base = Attempt.objects.filter(
        status__in=["SUBMITTED", "GRADED"],
        recipient__state="ASSIGNED", recipient__current_attempt_id=F("id"),
        recipient__assignment__version__exam__created_by=request.user,
    ).annotate(
        visibility_count=Count('visibility_events'),
        visibility_total_ms=Sum('visibility_events__duration_ms'),
        visibility_max_ms=Max('visibility_events__duration_ms'),
    )
    if status_filter == "SUBMITTED":
        rows = base.filter(pending_grading_condition())
    elif status_filter == "GRADED":
        rows = base.filter(status="GRADED")
    else:
        rows = base
    rows = rows.select_related("recipient__student", "recipient__assignment__version").prefetch_related("grade_releases").order_by("submitted_at")
    items = []
    for attempt in rows:
        has_manual = attempt.recipient.assignment.version.questions.filter(type__in=['TEXT', 'AUDIO']).exists()
        items.append({
            "attempt": attempt,
            "released": attempt.grade_releases.exists(),
            "has_manual": has_manual,
            "needs_visibility_review": (attempt.visibility_max_ms or 0) > 5000 and not attempt.visibility_reviewed_at,
        })
    pending_count = base.filter(pending_grading_condition()).count()
    graded_count = base.filter(status="GRADED").count()

    return render(
        request,
        "owner/grading_queue.html",
        owner_context(
            "grading",
            items=items,
            status_filter=status_filter,
            pending_count=pending_count,
            graded_count=graded_count,
        ),
    )


@never_cache
@owner_ui_required
def grading_detail(request, attempt_id):
    attempt = get_object_or_404(
        Attempt.objects.select_related("recipient__student", "recipient__assignment__version__exam"),
        pk=attempt_id,
        recipient__assignment__version__exam__created_by=request.user,
    )
    from apps.grading.services import set_visibility_deduction, visibility_deduction
    from apps.grading.models import Grade
    from decimal import Decimal
    from django.db.models import Sum
    if request.method == "POST" and request.POST.get("action") == "visibility_deduction":
        try:
            set_visibility_deduction(attempt.id, request.user, request.POST.get("deduction", ""))
            messages.success(request, "Đã lưu điểm trừ và đánh dấu đã xem xét.")
            return redirect("owner_grading_detail", attempt_id=attempt.id)
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    if request.method == "POST" and request.POST.get("action") == "review_visibility":
        attempt.visibility_reviewed_at = timezone.now()
        attempt.save(update_fields=["visibility_reviewed_at"])
        return redirect("owner_grading_detail", attempt_id=attempt.id)
    visibility_events = list(attempt.visibility_events.order_by("recorded_at"))
    visibility_total_seconds = round(sum(event.duration_ms for event in visibility_events) / 1000, 1)
    visibility_flagged = any(event.duration_ms > 5000 for event in visibility_events)
    return render(
        request,
        "owner/grading_detail.html",
        owner_context(
            "grading",
            attempt=attempt,
            student=attempt.recipient.student,
            assignment=attempt.recipient.assignment,
            is_current=attempt.recipient.current_attempt_id == attempt.id,
            visibility_events=visibility_events,
            visibility_total_seconds=visibility_total_seconds,
            visibility_flagged=visibility_flagged,
            visibility_deduction=visibility_deduction(attempt),
            total_grade=Grade.objects.filter(response__attempt=attempt).aggregate(total=Sum('points'))['total'] or Decimal('0'),
        ),
    )
