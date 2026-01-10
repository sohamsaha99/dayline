from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

from textual.message import Message
from textual.widget import Widget
from textual.widgets import ListItem, ListView, Static

from domain.models import FilterState


@dataclass(frozen=True)
class _NavEntry:
    group: str  # "builtin" | "project" | "tag"
    label: str
    value: str


class _NavItem(ListItem):
    def __init__(self, entry: _NavEntry) -> None:
        super().__init__()
        self.entry = entry
        self.label_widget = Static(entry.label)

    def compose(self):
        yield self.label_widget


class NavigationPanel(Widget):
    """Left panel: builtins + dynamic projects + dynamic tags."""

    class FilterChanged(Message):
        def __init__(self, filter_state: FilterState) -> None:
            super().__init__()
            self.filter_state = filter_state

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self._projects: List[str] = []
        self._tags: List[str] = []
        self._entries: List[_NavEntry] = []

    def compose(self):
        yield ListView(id="nav_list")

    def on_mount(self) -> None:
        self._rebuild_entries()
        self._render()

    def set_collections(self, projects: Iterable[str], tags: Iterable[str]) -> None:
        self._projects = sorted({p for p in projects if p})
        self._tags = sorted({t for t in tags if t})
        self._rebuild_entries()
        self._render()

    def _rebuild_entries(self) -> None:
        builtins = [
            _NavEntry("builtin", "All", "All"),
            _NavEntry("builtin", "Today", "Today"),
            _NavEntry("builtin", "Tomorrow", "Tomorrow"),
            _NavEntry("builtin", "Next 7 days", "Next 7 days"),
        ]
        projects = [_NavEntry("project", p, p) for p in self._projects]
        tags = [_NavEntry("tag", t, t) for t in self._tags]

        self._entries = []
        self._entries.extend(builtins)
        self._entries.append(_NavEntry("header", "— Projects —", ""))
        self._entries.append(_NavEntry("project_all", "All Projects", "__ALL__"))
        self._entries.extend(projects)
        self._entries.append(_NavEntry("header", "— Tags —", ""))
        self._entries.append(_NavEntry("tag_all", "All Tags", "__ALL__"))
        self._entries.extend(tags)

    def _render(self) -> None:
        if not self.is_mounted:
            return
        lv = self.query_one("#nav_list", ListView)
        lv.clear()

        for entry in self._entries:
            item = _NavItem(entry)
            # Headers are visually muted and non-selectable in practice; keep selectable but ignored on action.
            if entry.group == "header":
                item.label_widget.styles.color = "grey"
            lv.append(item)

        # Default selection: first builtin (All)
        if len(lv.children) > 0:
            lv.index = 0

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        item = event.item
        if not isinstance(item, _NavItem):
            return
        entry = item.entry

        if entry.group == "header":
            return

        if entry.group == "builtin":
            fs = FilterState(kind="builtin", value=entry.value)
        elif entry.group in ("project", "project_all"):
            fs = FilterState(kind="project", value=entry.value)
        elif entry.group in ("tag", "tag_all"):
            fs = FilterState(kind="tag", value=entry.value)
        else:
            return

        self.post_message(self.FilterChanged(fs))

