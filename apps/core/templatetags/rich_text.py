import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_UNDERLINE_ESCAPED_RE = re.compile(r"&lt;u&gt;([\s\S]*?)&lt;/u&gt;", re.IGNORECASE)


@register.filter(name="render_underline")
def render_underline(value):
    escaped = escape("" if value is None else str(value))
    rendered = _UNDERLINE_ESCAPED_RE.sub(
        r'<u style="text-underline-offset:2px">\1</u>',
        escaped,
    )
    return mark_safe(rendered)
