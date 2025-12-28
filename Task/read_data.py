from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from models import Task


class TaskwarriorError(RuntimeError):
    """Raised when the `task` command fails or returns unusable output."""


@dataclass(frozen=True)
class TaskExportResult:
    """Convenience wrapper for command + tasks (useful for debugging/logging)."""
    argv: List[str]
    tasks: List[Task]
    raw_stdout: str


def _run_task_export(filters: Optional[Sequence[str]] = None, *, task_bin: str = "task") -> TaskExportResult:
    """
    Run: task [filters...] export
    Returns parsed Task objects.

    Taskwarrior typically prints JSON array on stdout for `task export`.
    """
    filters = list(filters or [])
    argv = [task_bin, *filters, "export"]

    try:
        proc = subprocess.run(
                argv,
                check=False,
                capture_output=True,
                text=True,
                )
    except FileNotFoundError as e:
        raise TaskwarriorError(f"Taskwarrior binary not found: {task_bin!r}") from e

    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        raise TaskwarriorError(f"`{' '.join(argv)}` failed (exit {proc.returncode}): {stderr}")

    stdout = (proc.stdout or "").strip()
    if not stdout:
        # `task export` usually prints "[]" when empty, but be defensive
        return TaskExportResult(argv=argv, tasks=[], raw_stdout="")

    # Taskwarrior 'export' is usually a JSON array; occasionally may have newline issues.
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise TaskwarriorError(
                "Failed to parse JSON from `task export`. "
                "Expected a JSON array. Raw stdout preserved in result."
                ) from e

    if not isinstance(payload, list):
        raise TaskwarriorError(f"Unexpected JSON type from `task export`: {type(payload).__name__}, expected list")

    tasks: List[Task] = []
    for i, obj in enumerate(payload):
        if not isinstance(obj, dict):
            raise TaskwarriorError(f"Unexpected item type at index {i}: {type(obj).__name__}, expected dict")
        tasks.append(Task.from_dict(obj))

    return TaskExportResult(argv=argv, tasks=tasks, raw_stdout=stdout)


def export_tasks(*filters: str, task_bin: str = "task") -> List[Task]:
    """
    Export tasks from Taskwarrior and return them as `Task` dataclass objects.

    Usage:
        export_tasks()                          -> all tasks
        export_tasks("status:pending")          -> filtered
        export_tasks("project:Home", "+next")   -> multiple filters
    """
    return _run_task_export(filters=list(filters), task_bin=task_bin).tasks


def export_tasks_iter(*filters: str, task_bin: str = "task") -> Iterable[Task]:
    """
    Iterator version (still parses the whole JSON array first, because that's how `task export` outputs data).
    Provided mostly for API symmetry.
    """
    for t in export_tasks(*filters, task_bin=task_bin):
        yield t


if __name__ == "__main__":
    # Example usage:
    # tasks = export_tasks("status:pending")
    tasks = export_tasks()
    for t in tasks[:100]:
        print(t.uuid, t.status, t.description, t.annotations, t.depends)

