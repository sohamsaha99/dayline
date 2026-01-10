from __future__ import annotations

from typing import Awaitable, Callable, List, Optional

from textual.app import App
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, TextArea, DataTable
from textual import events

from domain.models import Task, Annotation
from utils.dates import normalize_user_datetime_to_taskwarrior


class TextCellEditor:
    """Overlay Input editor that sits on top of a DataTable cell."""

    def __init__(self, value: str) -> None:
        self.value = value

    async def edit_over_cell(
        self,
        app: App,
        table: DataTable,
        row: int,
        col: int,
        on_commit: Callable[[str], Awaitable[None]],
    ) -> None:
        # Best-effort placement: just mount an Input at top of table; v1 simplicity.
        # (Accurate pixel placement can be added later.)
        input_widget = Input(value=self.value, placeholder="Edit…")
        input_widget.styles.width = "100%"
        input_widget.styles.dock = "top"

        table.mount(input_widget)
        input_widget.focus()

        async def _cleanup() -> None:
            if input_widget.is_mounted:
                input_widget.remove()

        async def _commit() -> None:
            new_value = input_widget.value
            await _cleanup()
            await on_commit(new_value)

        async def _cancel() -> None:
            await _cleanup()

        async def handler(event: events.Key) -> None:
            if event.key == "enter":
                event.stop()
                await _commit()
            elif event.key == "escape":
                event.stop()
                await _cancel()

        input_widget.on_key = handler  # type: ignore[method-assign]


class TagsCellEditor:
    """Overlay editor for tags: comma/space separated string -> list."""

    def __init__(self, tags: List[str]) -> None:
        self.tags = tags

    async def edit_over_cell(
        self,
        app: App,
        table: DataTable,
        row: int,
        col: int,
        on_commit: Callable[[List[str]], Awaitable[None]],
    ) -> None:
        start = ", ".join(self.tags)
        input_widget = Input(value=start, placeholder="tag1, tag2 …")
        input_widget.styles.width = "100%"
        input_widget.styles.dock = "top"
        table.mount(input_widget)
        input_widget.focus()

        def parse_tags(raw: str) -> List[str]:
            parts = [p.strip() for p in raw.replace(";", ",").split(",")]
            tags = []
            for p in parts:
                if not p:
                    continue
                # allow "a b c" input too
                for sub in p.split():
                    s = sub.strip()
                    if s and s not in tags:
                        tags.append(s)
            return tags

        async def _cleanup() -> None:
            if input_widget.is_mounted:
                input_widget.remove()

        async def _commit() -> None:
            tags = parse_tags(input_widget.value)
            await _cleanup()
            await on_commit(tags)

        async def _cancel() -> None:
            await _cleanup()

        async def handler(event: events.Key) -> None:
            if event.key == "enter":
                event.stop()
                await _commit()
            elif event.key == "escape":
                event.stop()
                await _cancel()

        input_widget.on_key = handler  # type: ignore[method-assign]


class _SimpleValueModal(ModalScreen[Optional[str]]):
    DEFAULT_CSS = """
    _SimpleValueModal {
        align: center middle;
    }
    #dialog {
        width: 70%;
        max-width: 80;
        border: heavy $primary;
        padding: 1 2;
        background: $panel;
    }
    #buttons {
        height: auto;
        layout: horizontal;
        align: right middle;
    }
    """

    def __init__(self, title: str, initial_value: str, placeholder: str) -> None:
        super().__init__()
        self._title = title
        self._initial = initial_value
        self._placeholder = placeholder

    def compose(self):
        with Vertical(id="dialog"):
            yield Label(self._title)
            yield Input(value=self._initial, placeholder=self._placeholder, id="val")
            with Horizontal(id="buttons"):
                yield Button("Cancel", variant="default", id="cancel")
                yield Button("Save", variant="primary", id="save")

    def on_mount(self) -> None:
        self.query_one("#val", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
        elif event.button.id == "save":
            val = self.query_one("#val", Input).value.strip()
            self.dismiss(val)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            self.dismiss(None)


class DateTimeModal(_SimpleValueModal):
    """Edit a Taskwarrior datetime string (keep string; normalize gently)."""

    def __init__(self, title: str, initial_value: Optional[str]) -> None:
        super().__init__(
            title=title,
            initial_value=initial_value or "",
            placeholder="YYYY-MM-DD or YYYY-MM-DD HH:MM (local) — blank clears",
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
        elif event.button.id == "save":
            raw = self.query_one("#val", Input).value.strip()
            if not raw:
                self.dismiss("")
                return
            # Normalize to something Taskwarrior will accept on import; keep string.
            self.dismiss(normalize_user_datetime_to_taskwarrior(raw))


class PriorityModal(_SimpleValueModal):
    def __init__(self, initial_value: str) -> None:
        super().__init__("Edit Priority", initial_value, placeholder="H / M / L — blank clears")


class ProjectModal(_SimpleValueModal):
    def __init__(self, initial_value: str) -> None:
        super().__init__("Edit Project", initial_value, placeholder="project.name — blank clears")


class NotesModal(ModalScreen[Optional[Task]]):
    """Edit annotations/notes in a simple text area. Each line becomes an annotation entry."""

    DEFAULT_CSS = """
    NotesModal {
        align: center middle;
    }
    #dialog {
        width: 80%;
        height: 70%;
        max-width: 100;
        border: heavy $primary;
        padding: 1 2;
        background: $panel;
    }
    #buttons {
        height: auto;
        layout: horizontal;
        align: right middle;
    }
    """

    def __init__(self, task: Task) -> None:
        super().__init__()
        self.task = task

    def compose(self):
        with Vertical(id="dialog"):
            yield Label("Edit Notes / Annotations (one per line). Blank clears all.")
            text = "\n".join(a.description for a in (self.task.annotations or []))
            yield TextArea(text, id="notes")
            with Horizontal(id="buttons"):
                yield Button("Cancel", variant="default", id="cancel")
                yield Button("Save", variant="primary", id="save")

    def on_mount(self) -> None:
        self.query_one("#notes", TextArea).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
        elif event.button.id == "save":
            raw = self.query_one("#notes", TextArea).text
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            updated = self.task.copy()
            updated.annotations = [Annotation(entry=None, description=ln) for ln in lines]
            self.dismiss(updated)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            self.dismiss(None)

