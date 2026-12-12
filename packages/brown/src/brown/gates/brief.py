"""Brief gate: no draft starts without the author's own material.

A brief (`article_guideline.md`) must carry four fields only the author can fill: a story, a number,
a mistake and a stance. The gate reads them before any model call and refuses the run when one is
missing, empty or still holds the template's `<...>` prompt. Local and free: no model call.
"""

import re
from pathlib import Path

from brown.entities.exceptions import BrownException, InputNotFoundException

REQUIRED_FIELDS = ("story", "number", "mistake", "stance")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_FIELD = re.compile(r"^\s*[-*]\s+\*\*(story|number|mistake|stance):?\*\*:?[ \t]*(.*)$", re.I | re.M)
_PLACEHOLDERS = {"", "-", "tbd", "todo", "n/a", "none"}


class BriefIncompleteException(BrownException):
    """Raised when a brief lacks author material, before any model is called."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(
            "The brief is missing the author's own material. Fill these fields in article_guideline.md "
            f"before drafting: {', '.join(missing)}."
        )


def _is_placeholder(value: str) -> bool:
    value = value.strip()
    return value.lower() in _PLACEHOLDERS or (value.startswith("<") and value.endswith(">"))


def missing_brief_fields(brief: str) -> list[str]:
    """Return the required fields that are absent or still placeholder text, in template order."""
    values: dict[str, str] = {}
    for match in _FIELD.finditer(_COMMENT.sub("", brief)):
        values.setdefault(match.group(1).lower(), match.group(2))
    return [field for field in REQUIRED_FIELDS if _is_placeholder(values.get(field, ""))]


def require_complete_brief(brief_path: Path) -> None:
    """Raise unless the brief at `brief_path` exists and fills every required field."""
    if not brief_path.is_file():
        raise InputNotFoundException(brief_path)
    missing = missing_brief_fields(brief_path.read_text(encoding="utf-8"))
    if missing:
        raise BriefIncompleteException(missing)
