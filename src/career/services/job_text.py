"""Canonical text normalization for job descriptions captured from web sources.

Two independent problems are handled here and nowhere else:

* job titles captured from LinkedIn carry UI decorations (the "(Vaga
  verificada)" badge) and can repeat the same title twice when the card renders
  it in two places.  That string propagates to ``applications.role``, the
  ``job_description.md`` heading and the DOCX name, so it must be cleaned at the
  intake boundary before any fingerprint or persistence happens.
* external portals (Gupy, Inhire, Ashby, ...) return the description as raw
  HTML.  Persisting markup makes the fingerprint depend on styling attributes
  and sends markup to the Notion body.

Both helpers are idempotent and conservative: they must never rewrite a title
or description that is already clean, because a rewritten description would
invalidate the fingerprint of an already persisted application.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

__all__ = ["html_to_job_text", "normalize_job_title"]

_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "footer",
    "header",
    "main",
    "nav",
    "p",
    "section",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
}
_SKIP_TAGS = {"script", "style", "noscript", "template"}
_VOID_TAGS = {"br", "hr", "img", "input", "meta", "link"}

_TITLE_BADGES = (
    "(vaga verificada)",
    "(verified job)",
    "(promovida)",
    "(promoted)",
    "(repostada)",
    "(reposted)",
)
_REPEAT_SEPARATORS = ("...", " … ", " | ", " — ", " – ")


class _JobHTMLParser(HTMLParser):
    """Convert description HTML into a small, predictable markdown subset."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in _HEADING_TAGS:
            self._parts.append("\n\n## ")
        elif tag == "li":
            self._parts.append("\n- ")
        elif tag == "br":
            self._parts.append("\n")
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_depth:
            return
        if tag == "br":
            self._parts.append("\n")
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag in _HEADING_TAGS or tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if data:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def _collapse_inline_whitespace(text: str) -> str:
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = re.sub(r"[ \t\f\v]+", " ", line).strip()
        if stripped.startswith("## "):
            stripped = "## " + stripped[3:].strip()
        elif stripped.startswith("- "):
            stripped = "- " + stripped[2:].strip()
        lines.append(stripped)
    collapsed = "\n".join(lines)
    collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
    return collapsed.strip()


def html_to_job_text(value: str) -> str:
    """Return a clean markdown description for a captured job posting.

    Text without markup is returned unchanged (after whitespace collapsing), so
    already-persisted descriptions and pasted text keep their fingerprint.
    """

    text = value or ""
    if not text.strip():
        return ""
    if not re.search(r"</?[a-zA-Z][^>]*>", text):
        return _collapse_inline_whitespace(text)
    parser = _JobHTMLParser()
    parser.feed(text)
    parser.close()
    return _collapse_inline_whitespace(parser.text())


def _normalize_title_key(value: str) -> str:
    normalized = re.sub(r"\s+", " ", value or "").strip().casefold()
    return normalized.strip(" -|·•—–")


def normalize_job_title(value: str) -> str:
    """Strip UI badges and collapse a title that the card rendered twice.

    Conservative by design: only the known badges and an exact repetition after
    a known separator are removed.  Parentheses that belong to the job title
    (for example ``Gerente (Backoffice)``) are preserved.
    """

    text = re.sub(r"\s+", " ", value or "").strip()
    if not text:
        return ""
    for badge in _TITLE_BADGES:
        text = re.sub(re.escape(badge), " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    for separator in _REPEAT_SEPARATORS:
        if separator not in text:
            continue
        head, _, tail = text.partition(separator)
        if _normalize_title_key(head) and _normalize_title_key(head) == _normalize_title_key(tail):
            text = head.strip()
            break
    # LinkedIn also concatenates the repeated label with no separator at all
    # once the badge is stripped ("Director, MTI COE Director, MTI COE").
    repeated = re.match(r"^(.{4,}?)\s+\1$", text, flags=re.IGNORECASE)
    if repeated:
        text = repeated.group(1)
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" -|·•—–")
