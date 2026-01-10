from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from rich.text import Text
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, DataTable, Static
from textual.containers import Horizontal

from domain.models import Task
from ui.editors import (
    TextCellEditor,
    TagsCellEditor,
    DateTimeModal,
    PriorityModal,
    ProjectModal,
    NotesModal,
)
from utils.dates import format_task_dt_for_table


class TaskTablePanel(Widget):
    """Middle panel: DataTable with inline-like editors (overlay/modals)."""

    class TaskEdited(Message):
        def __init__(self, task: Task) -> None:
            super().__init__()
            self.task = task

    class TaskCompletionToggled(Message):
        def __init__(self, task: Task) -> None:
            super().__init__()
            self.task = task

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self.show_completed: bool = False
        self._tasks: List[Task] = []
        self._row_to_uuid: Dict[int, str] = {}

        # Track which cell is active for editor placement
        self._active_cell: Optional[Tuple[int, int]] = None

    def compose(self):
        with Horizontal():
            yield Button("Toggle Completed (c)", id="toggle_completed_btn", variant="default")
            yield Button("Refresh (r)", id="refresh_btn", variant="primary")
        yield DataTable(id="tasks_table", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#tasks_table", DataTable)
        table.cursor_type = "cell"
        table.focus()

        table.add_column("✔", width=3)
        table.add_column("Description", width=40)
        table.add_column("Due", width=16)
        table.add_column("Scheduled", width=16)
        table.add_column("Tags", width=18)
        table.add_column("Project", width=18)
        table.add_column("Priority", width=9)
        table.add_column("Urgency", width=9)
        table.add_column("Notes", width=22)

    def toggle_show_completed(self) -> None:
        self.show_completed = not self.show_completed

    def set_tasks(self, tasks: List[Task]) -> None:
        self._tasks = tasks
        self._render()

    def _render(self) -> None:
        if not self.is_mounted:
            return
        table = self.query_one("#tasks_table", DataTable)
        table.clear(columns=False)

        self._row_to_uuid.clear()

        for idx, task in enumerate(self._tasks):
            checkbox = "[x]" if task.status == "completed" else "[ ]"
            desc = task.description or ""
            due = format_task_dt_for_table(task.due)
            sched = format_task_dt_for_table(task.scheduled)
            tags = ", ".join(task.tags) if task.tags else ""
            project = task.project or ""
            priority = task.priority or ""
            urgency = f"{task.urgency:.2f}" if task.urgency is not None else ""
            notes = task.notes_preview()

            # Mute completed tasks visually
            if task.status == "completed":
                row = (
                    Text(checkbox, style="grey50"),
                    Text(desc, style="grey50"),
                    Text(due, style="grey50"),
                    Text(sched, style="grey50"),
                    Text(tags, style="grey50"),
                    Text(project, style="grey50"),
                    Text(priority, style="grey50"),
                    Text(urgency, style="grey50"),
                    Text(notes, style="grey50"),
                )
            else:
                row = (checkbox, desc, due, sched, tags, project, priority, urgency, notes)

            table.add_row(*row, key=task.uuid)
            self._row_to_uuid[idx] = task.uuid

        # Keep cursor stable-ish
        if table.row_count:
            table.move_cursor(row=0, column=1, scroll=False)

    def _task_for_row_key(self, row_key: str) -> Optional[Task]:
        for t in self._tasks:
            if t.uuid == row_key:
                return t
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "toggle_completed_btn":
            self.toggle_show_completed()
            # Actual re-filter handled by App via keybinding; keep button minimal.
        elif event.button.id == "refresh_btn":
            # App binding handles refresh; here we just bubble up by simulating key
            self.app.action_refresh()

    def on_data_table_cell_selected(self, event: DataTable.CellSelected) -> None:
        self._active_cell = (event.coordinate.row, event.coordinate.column)

        # Click on checkbox toggles completion immediately
        if event.coordinate.column == 0:
            row_key = str(event.cell_key.row_key)
            task = self._task_for_row_key(row_key)
            if not task:
                return
            task = task.copy()
            task.status = "pending" if task.status == "completed" else "completed"
            self._replace_task(task)
            self.post_message(self.TaskCompletionToggled(task))

    def on_data_table_cell_highlighted(self, event: DataTable.CellHighlighted) -> None:
        # Track highlight for Enter-to-edit convenience
        self._active_cell = (event.coordinate.row, event.coordinate.column)

    async def on_data_table_cell_activated(self, event: DataTable.CellActivated) -> None:
        """Double-click / Enter activates edit for editable columns."""
        await self._edit_active_cell()

    async def on_key(self, event) -> None:
        # Provide a simple edit key too
        if event.key == "enter":
            await self._edit_active_cell()

    async def _edit_active_cell(self) -> None:
        table = self.query_one("#tasks_table", DataTable)
        if not self._active_cell:
            return
        row, col = self._active_cell
        if row < 0 or col < 0 or row >= table.row_count:
            return

        row_key = str(table.get_row_key(row))
        task = self._task_for_row_key(row_key)
        if not task:
            return

        # Non-editable columns: checkbox(0), urgency(7)
        if col in (0, 7):
            return

        # Column mapping:
        # 1 desc, 2 due, 3 scheduled, 4 tags, 5 project, 6 priority, 8 notes
        if col == 1:
            await self._edit_text_overlay(task, row, col, field="description")
        elif col == 2:
            await self._edit_datetime_modal(task, field="due")
        elif col == 3:
            await self._edit_datetime_modal(task, field="scheduled")
        elif col == 4:
            await self._edit_tags_overlay(task, row, col)
        elif col == 5:
            await self._edit_project_modal(task)
        elif col == 6:
            await self._edit_priority_modal(task)
        elif col == 8:
            await self._edit_notes_modal(task)

    async def _edit_text_overlay(self, task: Task, row: int, col: int, field: str) -> None:
        table = self.query_one("#tasks_table", DataTable)
        value = getattr(task, field) or ""
        editor = TextCellEditor(value=value)

        async def commit(new_value: str) -> None:
            updated = task.copy()
            setattr(updated, field, new_value.strip())
            self._replace_task(updated)
            self.post_message(self.TaskEdited(updated))

        await editor.edit_over_cell(self.app, table, row=row, col=col, on_commit=commit)

    async def _edit_tags_overlay(self, task: Task, row: int, col: int) -> None:
        table = self.query_one("#tasks_table", DataTable)
        editor = TagsCellEditor(tags=task.tags)

        async def commit(new_tags: List[str]) -> None:
            updated = task.copy()
            updated.tags = new_tags
            self._replace_task(updated)
            self.post_message(self.TaskEdited(updated))

        await editor.edit_over_cell(self.app, table, row=row, col=col, on_commit=commit)

    async def _edit_datetime_modal(self, task: Task, field: str) -> None:
        initial = getattr(task, field)
        modal = DateTimeModal(title=f"Edit {field.title()}", initial_value=initial)

        result = await self.app.push_screen_wait(modal)
        if result is None:
            return

        updated = task.copy()
        setattr(updated, field, result or None)
        self._replace_task(updated)
        self.post_message(self.TaskEdited(updated))

    async def _edit_priority_modal(self, task: Task) -> None:
        modal = PriorityModal(initial_value=task.priority or "")
        result = await self.app.push_screen_wait(modal)
        if result is None:
            return
        updated = task.copy()
        updated.priority = result or None
        self._replace_task(updated)
        self.post_message(self.TaskEdited(updated))

    async def _edit_project_modal(self, task: Task) -> None:
        modal = ProjectModal(initial_value=task.project or "")
        result = await self.app.push_screen_wait(modal)
        if result is None:
            return
        updated = task.copy()
        updated.project = result or None
        self._replace_task(updated)
        self.post_message(self.TaskEdited(updated))

    async def _edit_notes_modal(self, task: Task) -> None:
        modal = NotesModal(task=task)
        result = await self.app.push_screen_wait(modal)
        if result is None:
            return
        updated = result
        self._replace_task(updated)
        self.post_message(self.TaskEdited(updated))

    def _replace_task(self, updated: Task) -> None:
        # Replace in local list and re-render (simple, safe for v1)
        self._tasks = [updated if t.uuid == updated.uuid else t for t in self._tasks]
        self._render()

