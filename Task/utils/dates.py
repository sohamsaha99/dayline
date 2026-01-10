from __future__ import annotations

from datetime import datetime, date, timedelta
from typing import Optional

from domain.models import Task


def _try_parse_tw_dt(dt_str: str) -> Optional[datetime]:
    """
    Parse Taskwarrior-like datetime strings.
    Taskwarrior commonly uses ISO-ish forms (often with 'Z').
    We keep strings in the model; parse only for UI/filtering.
    """
    s = dt_str.strip()
    if not s:
        return None

    # Normalize 'Z' to +00:00 for fromisoformat
    if s.endswith("Z"):
        s2 = s[:-1] + "+00:00"
    else:
        s2 = s

    # Try common forms
    for fmt in (
        None,  # fromisoformat
        "%Y%m%dT%H%M%SZ",
        "%Y%m%dT%H%M%S",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            if fmt is None:
                return datetime.fromisoformat(s2)
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def now_local_date() -> date:
    return datetime.now().date()


def format_task_dt_for_table(dt_str: Optional[str]) -> str:
    if not dt_str:
        return ""
    dt = _try_parse_tw_dt(dt_str)
    if dt is None:
        return dt_str
    # Display compact local date/time
    if dt.time().hour == 0 and dt.time().minute == 0 and dt.time().second == 0:
        return dt.strftime("%Y-%m-%d")
    return dt.strftime("%Y-%m-%d %H:%M")


def normalize_user_datetime_to_taskwarrior(raw: str) -> str:
    """
    Accepts:
      - YYYY-MM-DD
      - YYYY-MM-DD HH:MM
    Returns an ISO-like string (local naive). Taskwarrior can import various forms;
    we keep this practical and minimal for v1.
    """
    s = raw.strip()
    if len(s) == 10:
        # date only
        return s
    # datetime
    try:
        dt = datetime.strptime(s, "%Y-%m-%d %H:%M")
        return dt.strftime("%Y-%m-%dT%H:%M:00")
    except ValueError:
        # If user already typed something ISO-ish, just pass through.
        return s


def is_due_or_scheduled_in_bucket(task: Task, bucket: str) -> bool:
    """
    Bucket filter:
      - Today / Tomorrow / Next 7 days
    Applies to due OR scheduled (if present).
    """
    today = now_local_date()
    if bucket == "Today":
        start = today
        end = today
    elif bucket == "Tomorrow":
        start = today + timedelta(days=1)
        end = start
    elif bucket == "Next 7 days":
        start = today
        end = today + timedelta(days=6)
    else:
        return True

    def in_range(dt_str: Optional[str]) -> bool:
        if not dt_str:
            return False
        dt = _try_parse_tw_dt(dt_str)
        if dt is None:
            return False
        d = dt.date()
        return start <= d <= end

    return in_range(task.due) or in_range(task.scheduled)

