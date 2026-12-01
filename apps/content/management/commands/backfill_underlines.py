import csv
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.content.models import Question, QuestionOption

_TAG_RE = re.compile(r"</?u>", re.IGNORECASE)
_OPT_COLS = ("option_a", "option_b", "option_c", "option_d", "option_e", "option_f")


def _strip_u(text):
    return _TAG_RE.sub("", (text or "")).strip()


def _normalize_ws(text):
    return " ".join(_strip_u(text).split())


def _load_underlined_rows(csv_dir):
    prompt_map = {}
    choice_map = {}
    for path in sorted(Path(csv_dir).glob("*.csv")):
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                prompt = (row.get("prompt") or "").strip()
                opts = [(row.get(c) or "").strip() for c in _OPT_COLS if (row.get(c) or "").strip()]
                if "<u>" not in prompt.lower() and not any("<u>" in o.lower() for o in opts):
                    continue
                if "<u>" in prompt.lower():
                    prompt_map[_normalize_ws(prompt)] = prompt
                if any("<u>" in o.lower() for o in opts):
                    key = frozenset(_normalize_ws(o).lower() for o in opts)
                    choice_map[key] = {_normalize_ws(o).lower(): o for o in opts}
    return prompt_map, choice_map


class Command(BaseCommand):
    help = "Backfill <u>...</u> underline markup into existing DB questions/options from quizzes_csv/."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report changes without saving.")
        parser.add_argument(
            "--csv-dir",
            default=str(Path(settings.BASE_DIR) / "quizzes_csv"),
            help="Directory containing source CSV files with <u>...</u> markup.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        prompt_map, choice_map = _load_underlined_rows(options["csv_dir"])
        updated_prompts = 0
        updated_options = 0

        qs = Question.objects.filter(prompt__icontains="underlined").prefetch_related("options")
        with transaction.atomic():
            for q in qs:
                norm_prompt = _normalize_ws(q.prompt)
                new_prompt = prompt_map.get(norm_prompt)
                if new_prompt and q.prompt != new_prompt:
                    updated_prompts += 1
                    if not dry_run:
                        q.prompt = new_prompt
                        q.save(update_fields=["prompt"])

                opts = list(q.options.all())
                opt_key = frozenset(_normalize_ws(o.content).lower() for o in opts)
                replacement_by_norm = choice_map.get(opt_key)
                if replacement_by_norm:
                    for opt in opts:
                        new_content = replacement_by_norm.get(_normalize_ws(opt.content).lower())
                        if new_content and opt.content != new_content:
                            updated_options += 1
                            if not dry_run:
                                opt.content = new_content
                                opt.save(update_fields=["content"])

            if dry_run:
                transaction.set_rollback(True)

        prefix = "[DRY RUN] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Updated {updated_prompts} question prompt(s) and {updated_options} option(s)."
            )
        )
