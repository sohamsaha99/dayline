from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Mapping, Optional
import re


TaskStatus = Literal["pending", "deleted", "completed", "waiting", "recurring"]
Priority = Literal["H", "M", "L"]


# Taskwarrior "datetime" format: YYYYMMDDTHHMMSSZ (UTC)
_TW_DATE_RE = re.compile(r"^\d{8}T\d{6}Z$")


def parse_tw_date(value: str) -> datetime:
    """Parse Taskwarrior Date: YYYYMMDDTHHMMSSZ (UTC)."""
    if not _TW_DATE_RE.match(value):
        raise ValueError(f"Invalid Taskwarrior date: {value!r}")
    dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ")
    return dt.replace(tzinfo=timezone.utc)


def format_tw_date(dt: datetime) -> str:
    """Format datetime as Taskwarrior Date in UTC: YYYYMMDDTHHMMSSZ."""
    if dt.tzinfo is None:
        # Assume naive is UTC (common in task tooling), but make it explicit.
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y%m%dT%H%M%SZ")


@dataclass(frozen=True)
class Annotation:
    """
    Taskwarrior one annotation object:
      {"entry":"20120110T234212Z","description":"..."}
    """
    entry: datetime
    description: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Annotation":
        return cls(
                entry=parse_tw_date(str(data["entry"])),
                description=str(data["description"]),
                )

    def to_dict(self) -> Dict[str, Any]:
        return {
                "entry": format_tw_date(self.entry),
                "description": self.description,
                }


@dataclass
class Task:
    """
    Taskwarrior task object (JSON).
    See https://github.com/GothenburgBitFactory/taskwarrior/blob/develop/doc/devel/rfcs/task.md
    Required fields (always): uuid, status, entry, description

    Notes:
    - Unknown/unrecognized fields are preserved in `uda` (User Defined Attributes / extra fields).
    - `depends` is represented as a raw string per the spec (comma-separated UUIDs).
    - `recur` is a raw duration string.
    - `mask` is stored as a raw string (e.g. "+++-") even though described as an array in prose.
    """
    # Required
    uuid: str
    status: TaskStatus
    entry: datetime
    description: str

    # Optional standard attributes
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    due: Optional[datetime] = None
    until: Optional[datetime] = None
    wait: Optional[datetime] = None
    modified: Optional[datetime] = None
    scheduled: Optional[datetime] = None

    recur: Optional[str] = None
    mask: Optional[str] = None
    imask: Optional[int] = None
    parent: Optional[str] = None

    project: Optional[str] = None
    priority: Optional[Priority] = None
    depends: Optional[str] = None

    tags: List[str] = field(default_factory=list)
    annotations: List[Annotation] = field(default_factory=list)

    # Unknown/extra fields (UDAs and any future attributes)
    uda: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """Validate key constraints described in the spec."""
        # Basic required fields
        if not self.uuid:
            raise ValueError("uuid is required")
        if self.status not in ("pending", "deleted", "completed", "waiting", "recurring"):
            raise ValueError(f"Invalid status: {self.status!r}")
        if not isinstance(self.entry, datetime):
            raise ValueError("entry must be a datetime")
        if not self.description:
            raise ValueError("description is required")

        # Status-specific requirements
        if self.status in ("deleted", "completed"):
            if self.end is None:
                raise ValueError(f"end is required when status={self.status!r}")
            if self.modified is None:
                raise ValueError(f"modified is required when status={self.status!r}")

        if self.status == "waiting":
            if self.wait is None:
                raise ValueError("wait is required when status='waiting'")

        if self.status == "recurring":
            if not self.recur:
                raise ValueError("recur is required when status='recurring'")
            if self.due is None:
                raise ValueError("due is required when status='recurring'")

        # end is only valid for completed/deleted
        if self.end is not None and self.status not in ("completed", "deleted"):
            raise ValueError("end may only be present when status is 'completed' or 'deleted'")

        # Recurring child expectations (best-effort; spec says imask is internal)
        if self.parent is not None and self.status != "recurring":
            # children are typically pending/waiting/completed/deleted; parent points to recurring template
            pass

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Task":
        """Parse from a Taskwarrior task JSON object (already decoded)."""
        data = dict(data)  # copy so we can pop known keys

        def pop_date(key: str) -> Optional[datetime]:
            v = data.pop(key, None)
            if v is None:
                return None
            return parse_tw_date(str(v))

        # Required
        uuid = str(data.pop("uuid"))
        status = str(data.pop("status"))
        entry = parse_tw_date(str(data.pop("entry")))
        description = str(data.pop("description"))

        # Lists
        tags_val = data.pop("tags", None)
        tags = [str(x) for x in tags_val] if isinstance(tags_val, list) else []

        ann_val = data.pop("annotations", None)
        annotations: List[Annotation] = []
        if isinstance(ann_val, list):
            annotations = [Annotation.from_dict(a) for a in ann_val]

        task = cls(
                uuid=uuid,
                status=status,  # type: ignore[assignment]
                entry=entry,
                description=description,

                start=pop_date("start"),
                end=pop_date("end"),
                due=pop_date("due"),
                until=pop_date("until"),
                wait=pop_date("wait"),
                modified=pop_date("modified"),
                scheduled=pop_date("scheduled"),

                recur=data.pop("recur", None),
                mask=data.pop("mask", None),
                imask=(int(data.pop("imask")) if "imask" in data else None),
                parent=(str(data.pop("parent")) if "parent" in data else None),

                project=(str(data.pop("project")) if "project" in data else None),
                priority=(data.pop("priority", None)),
                depends=(str(data.pop("depends")) if "depends" in data else None),

                tags=tags,
                annotations=annotations,

                uda=data,  # whatever remains
                )

        # Normalize priority if present
        if task.priority is not None:
            task.priority = str(task.priority)  # type: ignore[assignment]

        task.validate()
        return task

    def to_dict(self, *, include_empty_lists: bool = False) -> Dict[str, Any]:
        """Serialize to a Taskwarrior-compatible dict (omit blank/None values)."""
        out: Dict[str, Any] = {
                "uuid": self.uuid,
                "status": self.status,
                "entry": format_tw_date(self.entry),
                "description": self.description,
                }

        def put_date(key: str, value: Optional[datetime]) -> None:
            if value is not None:
                out[key] = format_tw_date(value)

        put_date("start", self.start)
        put_date("end", self.end)
        put_date("due", self.due)
        put_date("until", self.until)
        put_date("wait", self.wait)
        put_date("modified", self.modified)
        put_date("scheduled", self.scheduled)

        if self.recur:
            out["recur"] = self.recur
        if self.mask:
            out["mask"] = self.mask
        if self.imask is not None:
            out["imask"] = int(self.imask)
        if self.parent:
            out["parent"] = self.parent

        if self.project:
            out["project"] = self.project
        if self.priority:
            out["priority"] = self.priority
        if self.depends:
            out["depends"] = self.depends

        if include_empty_lists or self.tags:
            out["tags"] = list(self.tags)
        if include_empty_lists or self.annotations:
            out["annotations"] = [a.to_dict() for a in self.annotations]

        # Preserve UDA / unknown fields
        for k, v in self.uda.items():
            if v is None:
                continue
            out[k] = v

        return out

