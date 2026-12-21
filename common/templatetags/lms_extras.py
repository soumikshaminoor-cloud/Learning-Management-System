import re
from urllib.parse import parse_qs, urlparse

from django import template
from django.utils.html import format_html

register = template.Library()

STATUS_BADGES = {
    "Not Started": "secondary",
    "In Progress": "primary",
    "Completed": "success",
    "Awaiting Quiz": "warning",
    "Quiz Passed": "info",
    "Certificate Available": "success",
    "Unavailable": "dark",
}


@register.filter
def status_badge(status):
    return STATUS_BADGES.get(status, "secondary")


@register.filter
def duration_fmt(minutes):
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        return "—"
    if minutes <= 0:
        return "—"
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}h {m}m"
    return f"{h}h" if h else f"{m}m"


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def pct_int(value):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return 0


@register.simple_tag
def video_embed(url):
    """Render a safe embed for YouTube/Vimeo URLs or a <video> tag for direct media files."""
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return ""
    host = (parsed.hostname or "").lower().removeprefix("www.")
    src = None
    if host in {"youtube.com", "m.youtube.com", "youtube-nocookie.com"}:
        vid = parse_qs(parsed.query).get("v", [None])[0]
        if not vid:
            m = re.match(r"^/(?:embed|shorts|live)/([\w-]{6,})", parsed.path)
            vid = m.group(1) if m else None
        if vid and re.fullmatch(r"[\w-]{6,}", vid):
            src = f"https://www.youtube-nocookie.com/embed/{vid}"
    elif host == "youtu.be":
        vid = parsed.path.strip("/")
        if re.fullmatch(r"[\w-]{6,}", vid):
            src = f"https://www.youtube-nocookie.com/embed/{vid}"
    elif host == "vimeo.com":
        m = re.match(r"^/(\d+)", parsed.path)
        if m:
            src = f"https://player.vimeo.com/video/{m.group(1)}"
    if src:
        return format_html(
            '<div class="ratio ratio-16x9 rounded overflow-hidden bg-dark"><iframe src="{}" title="Lesson video" '
            'allow="accelerometer; encrypted-media; picture-in-picture" allowfullscreen loading="lazy" '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe></div>', src)
    if re.search(r"\.(mp4|webm|ogg)$", parsed.path, re.I):
        return format_html('<video class="w-100 rounded bg-dark" controls preload="metadata" src="{}"></video>', url)
    return format_html(
        '<a class="btn btn-outline-primary" href="{}" target="_blank" rel="noopener noreferrer">'
        '<i class="bi bi-play-circle me-1"></i>Open video</a>', url)


@register.simple_tag(takes_context=True)
def nav_active(context, *prefixes):
    """Return 'active' when the current view name starts with any of the prefixes."""
    match = getattr(context["request"], "resolver_match", None)
    name = match.view_name if match else ""
    return "active" if any(name.startswith(p) for p in prefixes) else ""
