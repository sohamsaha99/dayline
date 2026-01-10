from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static

from services.task_service import TaskService
from backend.taskwarrior import TaskwarriorGateway
from ui.navigation import NavigationPanel
from ui.task_table import TaskTablePanel
from domain.models import FilterState


class TodoApp(App):
    """TickTick-like 3-panel TUI for Taskwarrior (To-Do module only)."""

    CSS = """
    Screen {
        background: $surface;
    }

    #root {
        height: 100%;
    }

    #main {
        height: 1fr;
    }

    #nav {
        width: 34;
        min-width: 28;
        border: tall $primary;
        background: $panel;
    }

    #tasks {
        width: 1fr;
        border: tall $primary;
        background: $panel;
    }

    #details {
        width: 0;
        display: none;
    }

    .panel-title {
        padding: 0 1;
        color: $text-muted;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh", "Refresh"),
        ("c", "toggle_completed", "Toggle completed"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.gateway = TaskwarriorGateway()
        self.service = TaskService(gateway=self.gateway)
        self.filter_state = FilterState(kind="builtin", value="All")

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with Vertical(id="root"):
            with Horizontal(id="main"):
                with Vertical(id="nav"):
                    yield Static("Navigation", classes="panel-title")
                    yield NavigationPanel(id="nav_panel")

                with Vertical(id="tasks"):
                    yield Static("Tasks", classes="panel-title")
                    yield TaskTablePanel(id="task_table")

                # Right panel intentionally omitted for v1 (kept pluggable later)
                with Vertical(id="details"):
                    yield Static("Details (future)")

            yield Footer()

    async def on_mount(self) -> None:
        # Initial load
        await self._refresh_all()

    async def _refresh_all(self) -> None:
        await self.service.refresh()
        nav = self.query_one(NavigationPanel)
        nav.set_collections(
            projects=self.service.get_all_projects(),
            tags=self.service.get_all_tags(),
        )
        table = self.query_one(TaskTablePanel)
        table.set_tasks(self.service.get_view(self.filter_state))

    async def action_refresh(self) -> None:
        # Refresh from Taskwarrior, but do not silently drop local edits:
        # Service ensures pending debounced saves are flushed first.
        await self.service.flush_updates()
        await self._refresh_all()

    async def action_toggle_completed(self) -> None:
        table = self.query_one(TaskTablePanel)
        table.toggle_show_completed()
        table.set_tasks(self.service.get_view(self.filter_state, show_completed=table.show_completed))

    async def on_navigation_panel_filter_changed(self, message: NavigationPanel.FilterChanged) -> None:
        self.filter_state = message.filter_state
        table = self.query_one(TaskTablePanel)
        table.set_tasks(self.service.get_view(self.filter_state, show_completed=table.show_completed))

    async def on_task_table_panel_task_edited(self, message: TaskTablePanel.TaskEdited) -> None:
        # Optimistic model already updated in the table; we debounce-save in the service.
        self.service.queue_update(message.task)
        # Optionally refresh urgency after save; keep light for v1.

    async def on_task_table_panel_task_completion_toggled(self, message: TaskTablePanel.TaskCompletionToggled) -> None:
        self.service.queue_update(message.task)
        # Immediately update view ordering to move completed to bottom/section.
        table = self.query_one(TaskTablePanel)
        table.set_tasks(self.service.get_view(self.filter_state, show_completed=table.show_completed))


if __name__ == "__main__":
    TodoApp().run()

