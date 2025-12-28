from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Sequence, Tuple

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, OptionList, Static
from textual import on

from read_data import export_tasks, TaskwarriorError
from models import Task


DATE_FILTERS: List[Tuple[str, str]] = [
    ("date:all", "All"),
    ("date:today", "Today"),
    ("date:tomorrow", "Tomorrow"),
    ("date:next7", "Next 7 days"),
]


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _to_local(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=None).astimezone()
    return dt.astimezone()


def _fmt_due(due: Optional[datetime]) -> str:
    if due is None:
        return ""
    local = _to_local(due)
    if local is None:
        return ""
    return local.strftime("%Y-%m-%d %H:%M")


def _tags_str(tags: Sequence[str]) -> str:
    return ", ".join(tags)


def _date_bucket_predicate(bucket_id: str, t: Task) -> bool:
    if bucket_id == "date:all":
        return True
    if t.due is None:
        return False

    now = _local_now()
    due_local = _to_local(t.due)
    if due_local is None:
        return False

    today = now.date()
    due_date = due_local.date()

    if bucket_id == "date:today":
        return due_date == today
    if bucket_id == "date:tomorrow":
        return due_date == (today + timedelta(days=1))
    if bucket_id == "date:next7":
        return today <= due_date <= (today + timedelta(days=7))
    return True


def _project_predicate(project_id: str, t: Task) -> bool:
    if project_id == "project:all":
        return True
    wanted = project_id.split(":", 1)[1]
    return (t.project or "") == wanted


def _tag_predicate(tag_id: str, t: Task) -> bool:
    if tag_id == "tag:all":
        return True
    wanted = tag_id.split(":", 1)[1]
    return wanted in (t.tags or [])


@dataclass
class Filters:
    date_bucket: str = "date:all"
    project: str = "project:all"
    tag: str = "tag:all"


class TaskTUI(App):
    # Load stylesheet from file
    CSS_PATH = "task_tui.tcss"

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.all_tasks: List[Task] = []
        self.filters = Filters()

    def compose(self) -> ComposeResult:
        with Horizontal(id="root"):
            with Vertical(id="left"):
                yield Static("Date", classes="section-title")
                yield OptionList(
                    *[label for _, label in DATE_FILTERS],
                    id="date_list",
                )

                yield Static("Projects", classes="section-title")
                yield OptionList("All Projects", id="project_list")

                yield Static("Tags", classes="section-title")
                yield OptionList("All Tags", id="tag_list")

            with Vertical(id="right"):
                table = DataTable(id="table")
                table.add_columns("Description", "Due", "Tags", "Project", "Priority")
                table.cursor_type = "row"
                yield table
                yield Static("", id="status_line")

    async def on_mount(self) -> None:
        self.query_one("#date_list", OptionList).index = 0
        self.query_one("#project_list", OptionList).index = 0
        self.query_one("#tag_list", OptionList).index = 0
        await self.load_and_render()

    def action_refresh(self) -> None:
        self.call_later(self.load_and_render)

    async def load_and_render(self) -> None:
        status = self.query_one("#status_line", Static)
        status.update("Loading from Taskwarrior…")

        try:
            # Change to export_tasks("status:pending") if you only want pending by default
            self.all_tasks = export_tasks()
        except TaskwarriorError as e:
            self.all_tasks = []
            status.update(f"[Taskwarrior error] {e}")
            self._rebuild_left_lists(projects=[], tags=[])
            self._render_table([])
            return
        except Exception as e:
            self.all_tasks = []
            status.update(f"[Error] {e}")
            self._rebuild_left_lists(projects=[], tags=[])
            self._render_table([])
            return

        projects = sorted({t.project for t in self.all_tasks if t.project})
        tags = sorted({tag for t in self.all_tasks for tag in (t.tags or [])})

        self._rebuild_left_lists(projects=projects, tags=tags)

        filtered = self._apply_filters(self.all_tasks)
        self._render_table(filtered)
        status.update(self._status_text(filtered))

    def _rebuild_left_lists(self, *, projects: List[str], tags: List[str]) -> None:
        project_list = self.query_one("#project_list", OptionList)
        tag_list = self.query_one("#tag_list", OptionList)

        current_project = self.filters.project
        current_tag = self.filters.tag

        project_list.clear_options()
        project_list.add_option("All Projects")
        for p in projects:
            project_list.add_option(p)

        tag_list.clear_options()
        tag_list.add_option("All Tags")
        for tg in tags:
            tag_list.add_option(tg)

        project_list.index = self._find_option_index(project_list, current_project, kind="project")
        tag_list.index = self._find_option_index(tag_list, current_tag, kind="tag")

    def _find_option_index(self, opt_list: OptionList, current_id: str, *, kind: str) -> int:
        if kind == "project":
            if current_id == "project:all":
                return 0
            wanted = current_id.split(":", 1)[1]
            for i, opt in enumerate(opt_list.options):
                if opt.prompt == wanted:
                    return i
            return 0

        if kind == "tag":
            if current_id == "tag:all":
                return 0
            wanted = current_id.split(":", 1)[1]
            for i, opt in enumerate(opt_list.options):
                if opt.prompt == wanted:
                    return i
            return 0

        return 0

    def _apply_filters(self, tasks: Iterable[Task]) -> List[Task]:
        out: List[Task] = []
        for t in tasks:
            if not _date_bucket_predicate(self.filters.date_bucket, t):
                continue
            if not _project_predicate(self.filters.project, t):
                continue
            if not _tag_predicate(self.filters.tag, t):
                continue
            out.append(t)

        def sort_key(t: Task):
            due = _to_local(t.due)
            due_key = due if due is not None else datetime.max.replace(tzinfo=_local_now().tzinfo)
            return (due_key, (t.description or "").lower())

        out.sort(key=sort_key)
        return out

    def _render_table(self, tasks: List[Task]) -> None:
        table = self.query_one("#table", DataTable)
        table.clear()
        for t in tasks:
            table.add_row(
                t.description or "",
                _fmt_due(t.due),
                _tags_str(t.tags or []),
                t.project or "",
                (t.priority or ""),
            )
        table.auto_resize_columns = True

    def _status_text(self, filtered: List[Task]) -> str:
        date_label = dict(DATE_FILTERS).get(self.filters.date_bucket, self.filters.date_bucket)
        proj_label = "All Projects" if self.filters.project == "project:all" else self.filters.project.split(":", 1)[1]
        tag_label = "All Tags" if self.filters.tag == "tag:all" else self.filters.tag.split(":", 1)[1]
        return (
            f"Tasks: {len(filtered)} | Date: {date_label} | "
            f"Project: {proj_label} | Tag: {tag_label}  (r=refresh, q=quit)"
        )

    @on(OptionList.OptionSelected, "#date_list")
    def _date_selected(self, event: OptionList.OptionSelected) -> None:
        label = str(event.option.prompt)
        for fid, flabel in DATE_FILTERS:
            if flabel == label:
                self.filters.date_bucket = fid
                break
        filtered = self._apply_filters(self.all_tasks)
        self._render_table(filtered)
        self.query_one("#status_line", Static).update(self._status_text(filtered))

    @on(OptionList.OptionSelected, "#project_list")
    def _project_selected(self, event: OptionList.OptionSelected) -> None:
        label = str(event.option.prompt)
        self.filters.project = "project:all" if label == "All Projects" else f"project:{label}"
        filtered = self._apply_filters(self.all_tasks)
        self._render_table(filtered)
        self.query_one("#status_line", Static).update(self._status_text(filtered))

    @on(OptionList.OptionSelected, "#tag_list")
    def _tag_selected(self, event: OptionList.OptionSelected) -> None:
        label = str(event.option.prompt)
        self.filters.tag = "tag:all" if label == "All Tags" else f"tag:{label}"
        filtered = self._apply_filters(self.all_tasks)
        self._render_table(filtered)
        self.query_one("#status_line", Static).update(self._status_text(filtered))


if __name__ == "__main__":
    TaskTUI().run()

