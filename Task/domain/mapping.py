from __future__ import annotations

from typing import Any, Dict, List, Optional

from domain.models import Annotation, Task


def task_from_tw_json(obj: Dict[str, Any]) -> Task:
    annotations: List[Annotation] = []
    for a in obj.get("annotations", []) or []:
        if isinstance(a, dict):
            annotations.append(Annotation(entry=a.get("entry"), description=a.get("description", "")))

    urgency_val = obj.get("urgency")
    urgency = float(urgency_val) if isinstance(urgency_val, (int, float)) else None

    tags = obj.get("tags") or []
    if not isinstance(tags, list):
        tags = []

    return Task(
        uuid=obj["uuid"],
        id=obj.get("id"),
        description=obj.get("description", "") or "",
        status=obj.get("status", "pending") or "pending",
        due=obj.get("due"),
        scheduled=obj.get("scheduled"),
        project=obj.get("project"),
        tags=[str(t) for t in tags],
        priority=obj.get("priority"),
        urgency=urgency,
        end=obj.get("end"),
        annotations=annotations,
        raw=obj,
    )


def task_to_tw_json(task: Task) -> Dict[str, Any]:
    """
    Produce a Taskwarrior-compatible JSON object suitable for `task import`.

    Strategy:
    - Start from original raw export (task.raw) when available.
    - Apply updated fields.
    - Avoid heavy validation; keep datetime strings as-is.
    """
    base: Dict[str, Any] = dict(task.raw) if task.raw else {}

    # Required key
    base["uuid"] = task.uuid

    # Core fields
    base["description"] = task.description
    base["status"] = task.status

    # Optional fields: include only if set, else remove to "clear"
    _set_or_pop(base, "due", task.due)
    _set_or_pop(base, "scheduled", task.scheduled)
    _set_or_pop(base, "project", task.project)
    _set_or_pop(base, "priority", task.priority)

    if task.tags:
        base["tags"] = list(task.tags)
    else:
        base.pop("tags", None)

    # Annotations: Taskwarrior expects list of dicts {entry, description}.
    # For newly created annotations, entry may be omitted and Taskwarrior will set.
    if task.annotations:
        ann_list: List[Dict[str, Any]] = []
        for a in task.annotations:
            d: Dict[str, Any] = {"description": a.description}
            if a.entry:
                d["entry"] = a.entry
            ann_list.append(d)
        base["annotations"] = ann_list
    else:
        base.pop("annotations", None)

    return base


def _set_or_pop(d: Dict[str, Any], key: str, value: Optional[str]) -> None:
    if value is None or value == "":
        d.pop(key, None)
    else:
        d[key] = value

