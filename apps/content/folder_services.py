"""Folder management and ZIP/XLSX export services for the owner exam bank (Drive-like UI)."""
import io
import re
import uuid
import zipfile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook

from apps.accounts.models import AuditEvent

from .models import Exam, ExamFolder, ExamVersion, Tag
from .services import FIELDS


def _parse_uuid(raw, label="ID"):
    if raw is None or raw == "":
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"{label} không hợp lệ.") from exc


def _resolve_active_folder(owner, folder_id, for_update=False):
    parsed = _parse_uuid(folder_id, "Thư mục")
    if parsed is None:
        return None
    qs = ExamFolder.objects.filter(pk=parsed, created_by=owner, archived_at__isnull=True)
    if for_update:
        qs = qs.select_for_update()
    try:
        return qs.get()
    except ExamFolder.DoesNotExist as exc:
        raise ValidationError("Thư mục không tồn tại.") from exc


def _unique_sibling_name(owner, parent, base_name, exclude_id=None):
    qs = ExamFolder.objects.filter(created_by=owner, parent=parent, archived_at__isnull=True)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    if not qs.filter(name__iexact=base_name).exists():
        return base_name
    counter = 2
    while True:
        suffix = f" ({counter})"
        candidate = f"{base_name[: 150 - len(suffix)]}{suffix}"
        if not qs.filter(name__iexact=candidate).exists():
            return candidate
        counter += 1


@transaction.atomic
def create_folder(owner, name, parent_id=None):
    clean = (name or "").strip()
    if not 1 <= len(clean) <= 150:
        raise ValidationError("Tên thư mục phải từ 1 đến 150 ký tự.")
    parent = _resolve_active_folder(owner, parent_id) if parent_id else None
    if ExamFolder.objects.filter(
        created_by=owner,
        parent=parent,
        archived_at__isnull=True,
        name__iexact=clean,
    ).exists():
        raise ValidationError("Đã có thư mục cùng tên trong vị trí này.")
    folder = ExamFolder.objects.create(name=clean, parent=parent, created_by=owner)
    AuditEvent.objects.create(
        actor=owner,
        action="exam_folder.create",
        target_type="exam_folder",
        target_id=folder.id,
    )
    return folder


@transaction.atomic
def rename_folder(owner, folder_id, name):
    clean = (name or "").strip()
    if not 1 <= len(clean) <= 150:
        raise ValidationError("Tên thư mục phải từ 1 đến 150 ký tự.")
    folder = _resolve_active_folder(owner, folder_id, for_update=True)
    if folder is None:
        raise ValidationError("Thư mục không tồn tại.")
    if ExamFolder.objects.filter(
        created_by=owner,
        parent=folder.parent,
        archived_at__isnull=True,
        name__iexact=clean,
    ).exclude(pk=folder.pk).exists():
        raise ValidationError("Đã có thư mục cùng tên trong vị trí này.")
    folder.name = clean
    folder.save(update_fields=["name", "updated_at"])
    AuditEvent.objects.create(
        actor=owner,
        action="exam_folder.rename",
        target_type="exam_folder",
        target_id=folder.id,
    )
    return folder


@transaction.atomic
def delete_folder(owner, folder_id):
    folder = _resolve_active_folder(owner, folder_id, for_update=True)
    if folder is None:
        raise ValidationError("Thư mục không tồn tại.")
    parent = folder.parent
    Exam.objects.filter(
        folder=folder,
        created_by=owner,
        archived_at__isnull=True,
    ).update(folder=parent, updated_at=timezone.now())

    child_folders = list(
        ExamFolder.objects.select_for_update().filter(
            parent=folder,
            created_by=owner,
            archived_at__isnull=True,
        )
    )
    for child in child_folders:
        new_name = _unique_sibling_name(owner, parent, child.name, exclude_id=child.pk)
        child.parent = parent
        child.name = new_name
        child.save(update_fields=["parent", "name", "updated_at"])

    folder.archived_at = timezone.now()
    folder.save(update_fields=["archived_at", "updated_at"])
    AuditEvent.objects.create(
        actor=owner,
        action="exam_folder.delete",
        target_type="exam_folder",
        target_id=folder.id,
    )
    return parent.id if parent else None


@transaction.atomic
def move_exam(owner, exam_id, target_folder_id=None):
    parsed_exam = _parse_uuid(exam_id, "Đề bài")
    if parsed_exam is None:
        raise ValidationError("Thiếu mã đề bài.")
    try:
        exam = Exam.objects.select_for_update().get(
            pk=parsed_exam,
            created_by=owner,
            archived_at__isnull=True,
        )
    except Exam.DoesNotExist as exc:
        raise ValidationError("Đề bài không tồn tại.") from exc
    target_folder = _resolve_active_folder(owner, target_folder_id) if target_folder_id else None
    exam.folder = target_folder
    exam.save(update_fields=["folder", "updated_at"])
    return exam, target_folder


@transaction.atomic
def move_folder(owner, folder_id, target_folder_id=None):
    folder = _resolve_active_folder(owner, folder_id, for_update=True)
    if folder is None:
        raise ValidationError("Thư mục không tồn tại.")
    target_folder = _resolve_active_folder(owner, target_folder_id) if target_folder_id else None

    if target_folder is not None:
        cur = target_folder
        visited = set()
        while cur is not None and cur.id not in visited:
            if cur.id == folder.id:
                raise ValidationError("Không thể chuyển thư mục vào chính nó hoặc thư mục con của nó.")
            visited.add(cur.id)
            cur = cur.parent

    if ExamFolder.objects.filter(
        created_by=owner,
        parent=target_folder,
        archived_at__isnull=True,
        name__iexact=folder.name,
    ).exclude(pk=folder.pk).exists():
        raise ValidationError("Thư mục đích đã có thư mục trùng tên.")

    folder.parent = target_folder
    folder.save(update_fields=["parent", "updated_at"])
    return folder, target_folder


def get_folder_breadcrumbs(folder):
    if folder is None:
        return []
    crumbs = []
    visited = set()
    cur = folder
    while cur is not None and cur.id not in visited:
        visited.add(cur.id)
        crumbs.append(cur)
        cur = cur.parent
    crumbs.reverse()
    return crumbs


def get_folder_path_map(owner):
    folders = list(
        ExamFolder.objects.filter(created_by=owner, archived_at__isnull=True).order_by("name", "id")
    )
    by_id = {f.id: f for f in folders}
    path_map = {}

    def _build_path(fid):
        if fid in path_map:
            return path_map[fid]
        parts = []
        visited = set()
        cur = by_id.get(fid)
        while cur is not None and cur.id not in visited:
            visited.add(cur.id)
            parts.append(cur.name)
            cur = by_id.get(cur.parent_id)
        parts.reverse()
        label = " / ".join(parts)
        path_map[fid] = label
        return label

    for f in folders:
        _build_path(f.id)

    ordered = sorted(
        [{"id": str(f.id), "label": path_map[f.id]} for f in folders],
        key=lambda item: item["label"].casefold(),
    )
    return path_map, ordered


def sanitize_filename(name, fallback="untitled"):
    clean = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", (name or "").strip())
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if not clean:
        return fallback
    return clean[:100]


def export_exam_version_xlsx_bytes(version):
    wb = Workbook()
    ws = wb.active
    ws.title = "questions"
    ws.append(list(FIELDS))

    if version is not None:
        questions = (
            version.questions.select_related("passage__audio_asset")
            .prefetch_related("options", "answer_keys__option", "question_tags__tag", "match_words")
            .order_by("position")
        )
        for q in questions:
            opts = list(q.options.all())
            answer_keys = list(q.answer_keys.all())
            opt_cells = [""] * 6
            correct_str = ""

            if q.type in ("SINGLE_CHOICE", "MULTIPLE_CHOICE"):
                for idx, opt in enumerate(opts[:6]):
                    opt_cells[idx] = opt.content
                correct_keys = sorted(
                    {ak.option.key for ak in answer_keys if ak.option_id},
                    key=lambda k: k,
                )
                correct_str = "|".join(correct_keys)
            elif q.type == "STRESS_CHOICE":
                opt_cells[0] = "-".join(opt.content for opt in opts)
                if answer_keys:
                    ans_opt_id = answer_keys[0].option_id
                    for idx, opt in enumerate(opts, 1):
                        if opt.id == ans_opt_id:
                            correct_str = str(idx)
                            break
            elif q.type == "WORD_ORDER":
                opt_cells[0] = "|".join(opt.content for opt in opts)
                correct_str = ""
            elif q.type in ("SENTENCE_TRANSFORM", "WORD_FORM"):
                if opts:
                    opt_cells[0] = opts[0].content
                correct_str = "A"
            elif q.type == "MATCH_IMAGE":
                words = list(q.match_words.all())
                for idx, w in enumerate(words[:6]):
                    opt_cells[idx] = w.text
                correct_str = ""

            passage = q.passage
            topic_tags = [
                qt.tag.name for qt in q.question_tags.all() if qt.tag.kind == Tag.Kind.TOPIC
            ]
            error_tags = [
                qt.tag.name for qt in q.question_tags.all() if qt.tag.kind == Tag.Kind.ERROR
            ]

            row_dict = {
                "position": str(q.position),
                "type": q.type,
                "skill": q.skill,
                "difficulty": q.difficulty,
                "prompt": q.prompt,
                "max_points": f"{q.max_points:.2f}",
                "option_a": opt_cells[0],
                "option_b": opt_cells[1],
                "option_c": opt_cells[2],
                "option_d": opt_cells[3],
                "option_e": opt_cells[4],
                "option_f": opt_cells[5],
                "correct_options": correct_str,
                "passage_ref": passage.ref if passage else "",
                "passage_text": passage.text_body if passage else "",
                "audio_asset_id": str(passage.audio_asset_id) if (passage and passage.audio_asset_id) else "",
                "transcript": passage.transcript if passage else "",
                "topic_tags": "|".join(topic_tags),
                "error_tags": "|".join(error_tags),
                "explanation": q.explanation or "",
                "image_url": q.image_url or "",
            }
            ws.append([row_dict[field] for field in FIELDS])

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _pick_export_version(exam):
    versions = list(exam.versions.all())
    if not versions:
        return None
    non_archived = [v for v in versions if v.status != ExamVersion.Status.ARCHIVED]
    pool = non_archived or versions
    return max(pool, key=lambda v: v.number)


def export_folder_zip_bytes(owner, folder_id):
    try:
        root_folder = ExamFolder.objects.get(
            pk=folder_id,
            created_by=owner,
            archived_at__isnull=True,
        )
    except (ExamFolder.DoesNotExist, ValueError) as exc:
        raise ExamFolder.DoesNotExist("Thư mục không tồn tại.") from exc

    all_folders = list(
        ExamFolder.objects.filter(created_by=owner, archived_at__isnull=True).order_by("name", "id")
    )
    children_map = {}
    for f in all_folders:
        children_map.setdefault(f.parent_id, []).append(f)

    all_exams = list(
        Exam.objects.filter(
            created_by=owner,
            archived_at__isnull=True,
            folder__isnull=False,
        )
        .prefetch_related("versions")
        .order_by("title", "id")
    )
    exams_by_folder = {}
    for ex in all_exams:
        exams_by_folder.setdefault(ex.folder_id, []).append(ex)

    buf = io.BytesIO()
    root_name = sanitize_filename(root_folder.name, "folder")

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        def _walk(folder, prefix):
            folder_exams = exams_by_folder.get(folder.id, [])
            subfolders = children_map.get(folder.id, [])
            if not folder_exams and not subfolders:
                zf.writestr(f"{prefix}/", b"")
                return

            used_names = set()
            for ex in folder_exams:
                base = sanitize_filename(ex.title, "de-thi")
                candidate = base
                counter = 2
                while candidate.casefold() in used_names:
                    candidate = f"{base} ({counter})"
                    counter += 1
                used_names.add(candidate.casefold())
                version = _pick_export_version(ex)
                xlsx_bytes = export_exam_version_xlsx_bytes(version)
                zf.writestr(f"{prefix}/{candidate}.xlsx", xlsx_bytes)

            used_dirs = set()
            for sub in subfolders:
                base_dir = sanitize_filename(sub.name, "subfolder")
                candidate_dir = base_dir
                counter = 2
                while candidate_dir.casefold() in used_dirs:
                    candidate_dir = f"{base_dir} ({counter})"
                    counter += 1
                used_dirs.add(candidate_dir.casefold())
                _walk(sub, f"{prefix}/{candidate_dir}")

        _walk(root_folder, root_name)

    return buf.getvalue(), f"{root_name}.zip"
