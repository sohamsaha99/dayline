from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from backend.taskwarrior import TaskwarriorGateway
from domain.mapping import task_from_tw_json, task_to_tw_json
from domain.models import FilterState, Task
from utils.dates import (
    is_due_or_scheduled_in_bucket,
    now_local_date,
)
from utils.errors import BackendError


@dataclass
class _PendingSave:
    task: Task
    handle: asyncio.Task[None]


class TaskService:
    """
    Orchestration layer:
      - export + cache
      - dynamic projects/tags
      - filter+sort (pending by urgency desc, completed by end desc)
      - debounced updates via task import
    """

    def __init__(self, gateway: TaskwarriorGateway) -> None:
        self.gateway = gateway
        self._tasks_by_uuid: Dict[str, Task] = {}
        self._pending_saves: Dict[str, _PendingSave] = {}
        self._lock = asyncio.Lock()

    async def refresh(self) -> None:
        async with self._lock:
            res = self.gateway.export(filters=[])
            tasks = [task_from_tw_json(obj) for obj in res.tasks]
            self._tasks_by_uuid = {t.uuid: t for t in tasks}

    def get_all_projects(self) -> List[str]:
        return sorted({t.project for t in self._tasks_by_uuid.values() if t.project})

    def get_all_tags(self) -> List[str]:
        tags = set()
        for t in self._tasks_by_uuid.values():
            for tag in t.tags:
                tags.add(tag)
        return sorted(tags)

    def queue_update(self, task: Task, debounce_ms: int = 650) -> None:
        """
        Optimistic UI update already happened; schedule a debounced import.
        """
        self._tasks_by_uuid[task.uuid] = task

        # Cancel existing debounce if present
        if task.uuid in self._pending_saves:
            pending = self._pending_saves[task.uuid]
            pending.handle.cancel()

        async def _debounced() -> None:
            try:
                await asyncio.sleep(debounce_ms / 1000)
                await self._persist_task(task.uuid)
            except asyncio.CancelledError:
                return

        handle = asyncio.create_task(_debounced())
        self._pending_saves[task.uuid] = _PendingSave(task=task, handle=handle)

    async def flush_updates(self) -> None:
        """
        Ensure all debounced updates are persisted before a refresh.
        """
        pending = list(self._pending_saves.values())
        for p in pending:
            if not p.handle.done():
                p.handle.cancel()
        self._pending_saves.clear()

        # Persist everything currently in cache that was pending
        # (simple: persist all tasks that were queued before cancel)
        for p in pending:
            await self._persist_task(p.task.uuid)

    async def _persist_task(self, uuid: str) -> None:
        task = self._tasks_by_uuid.get(uuid)
        if not task:
            return
        obj = task_to_tw_json(task)
        self.gateway.import_tasks([obj])

        # After import, re-export the single task to update computed fields like urgency.
        # v1 approach: re-export all and recache (simpler, acceptable for first iteration).
        await self.refresh()

        # Clear pending marker if present
        self._pending_saves.pop(uuid, None)

    def get_view(self, filter_state: FilterState, show_completed: bool = False) -> List[Task]:
        tasks = list(self._tasks_by_uuid.values())

        # Default: pending only unless show_completed enabled (then show both, separated by sort).
        if not show_completed:
            tasks = [t for t in tasks if t.status != "completed"]

        tasks = self._apply_filters(tasks, filter_state)

        pending = [t for t in tasks if t.status != "completed"]
        completed = [t for t in tasks if t.status == "completed"]

        pending.sort(key=lambda t: (t.urgency if t.urgency is not None else -1e9), reverse=True)
        completed.sort(key=lambda t: (t.end or ""), reverse=True)

        if show_completed:
            return pending + completed
        return pending

    def _apply_filters(self, tasks: List[Task], fs: FilterState) -> List[Task]:
        # Builtin buckets:
        if fs.kind == "builtin":
            if fs.value == "All":
                return tasks
            if fs.value in ("Today", "Tomorrow", "Next 7 days"):
                return [t for t in tasks if is_due_or_scheduled_in_bucket(t, fs.value)]
            return tasks

        # Projects:
        if fs.kind == "project":
            if fs.value == "__ALL__":
                return tasks
            return [t for t in tasks if (t.project or "") == fs.value]

        # Tags:
        if fs.kind == "tag":
            if fs.value == "__ALL__":
                return tasks
            return [t for t in tasks if fs.value in (t.tags or [])]

        return tasks

