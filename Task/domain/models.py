from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Literal, Optional


FilterKind = Literal["builtin", "project", "tag"]


@dataclass(frozen=True)
class FilterState:
    kind: FilterKind
    value: str


@dataclass(frozen=True)
class Annotation:
    entry: Optional[str]  # Taskwarrior datetime string (may be absent for new)
    description: str


@dataclass(frozen=True)
class Task:
    uuid: str
    id: Optional[int] = None

    description: str = ""
    status: str = "pending"  # pending | completed | deleted (etc.)
    due: Optional[str] = None
    scheduled: Optional[str] = None
    project: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    priority: Optional[str] = None

    urgency: Optional[float] = None
    end: Optional[str] = None  # completion timestamp
    annotations: List[Annotation] = field(default_factory=list)

    # Raw JSON from Taskwarrior export for minimal-diff-ish imports.
    raw: Dict[str, Any] = field(default_factory=dict)

    def copy(self, **changes: Any) -> "Task":
        return replace(self, **changes)

    def notes_preview(self, max_len: int = 40) -> str:
        if not self.annotations:
            return ""
        s = "; ".join(a.description for a in self.annotations)
        return s if len(s) <= max_len else s[: max_len - 1] + "…"

