"""Short, visibly partial excerpts. Full reads keep the original Markdown."""

import re

# A description spans multiple lines. An overview event fits one excerpt,
# while a thread row can show both its opening and its most recent reply.
_DESCRIPTION_LINES = 12
_DESCRIPTION_CHARS = 700
TIMELINE_PREVIEW_CHARS = 200
THREAD_PREVIEW_CHARS = 110

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _next_fence(line: str, opened: str | None) -> str | None:
    match = _FENCE.match(line)
    if not match:
        return opened
    if not opened:
        return match[1]
    if match[1].startswith(opened) and not line[match.end() :].strip():
        return None
    return opened


def visible_lines(markdown: str) -> list[str]:
    """Skip standalone HTML template comments outside fenced code."""
    lines = []
    fence = None
    comment = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if not fence and (comment or stripped.startswith("<!--")):
            _, end, tail = stripped.partition("-->")
            comment = not end
            if not tail.strip():
                continue
            line = tail.lstrip()
        fence = _next_fence(line, fence)
        if line.strip() or fence:
            lines.append(line)
    return lines


def description_excerpt(body: str, title: str) -> tuple[str, bool]:
    visible = visible_lines(body)
    if visible and visible[0].strip().removeprefix("# ") == title:
        visible.pop(0)
    first_lines = "\n".join(visible[:_DESCRIPTION_LINES]).rstrip()
    text = first_lines[:_DESCRIPTION_CHARS].rstrip()
    if not text:
        return "(no visible description)", True
    clipped = len(visible) > _DESCRIPTION_LINES or len(first_lines) > _DESCRIPTION_CHARS
    # A cut inside a code block must not swallow the continuation or the rest of the overview.
    fence = None
    for line in text.splitlines():
        fence = _next_fence(line, fence)
    if fence:
        text += f"\n{fence}"
    if clipped:
        text += "\n…" if _FENCE.match(text.rsplit("\n", 1)[-1]) else "…"
    return text, text != body


def inline_excerpt(markdown: str, limit: int) -> tuple[str, bool]:
    text = " ".join(" ".join(visible_lines(markdown)).split())
    text = re.sub(r"^!\[([^\]]*)\]\([^)]+\)\s*", r"[\1] ", text)
    return text[:limit], len(text) > limit
