from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Static
from textual.widget import Widget
from textual import events


class Splitter(Widget):
    """A draggable vertical divider that resizes its sibling panes."""

    DEFAULT_CSS = """
    Splitter {
        width: 1;
        background: $surface;
    }
    Splitter.-dragging {
        background: $primary;
    }
    """

    def __init__(self, *, min_left: int = 10, min_right: int = 10) -> None:
        super().__init__()
        self.min_left = min_left
        self.min_right = min_right
        self._dragging = False
        self._start_screen_x = 0
        self._start_left_width = 0

    def on_mouse_down(self, event: events.MouseDown) -> None:
        self._dragging = True
        self.add_class("-dragging")
        self.capture_mouse()  # keep receiving mouse events during drag :contentReference[oaicite:1]{index=1}

        self._start_screen_x = event.screen_x
        left = self.parent.query_one("#left", Widget)
        self._start_left_width = left.size.width
        event.stop()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if not self._dragging:
            return

        container = self.parent  # the Horizontal container
        left = container.query_one("#left", Widget)
        right = container.query_one("#right", Widget)

        dx = event.screen_x - self._start_screen_x
        new_left = self._start_left_width + dx

        total = container.size.width
        splitter_w = self.size.width
        max_left = max(self.min_left, total - splitter_w - self.min_right)

        new_left = max(self.min_left, min(new_left, max_left))

        # Apply widths. Using integer cell widths keeps it predictable in terminals.
        left.styles.width = new_left
        right.styles.width = max(1, total - splitter_w - new_left)

        event.stop()

    def on_mouse_up(self, event: events.MouseUp) -> None:
        if not self._dragging:
            return
        self._dragging = False
        self.remove_class("-dragging")
        self.release_mouse()
        event.stop()


class SplitApp(App):
    CSS = """
    #root {
        height: 100%;
        width: 100%;
        layout: horizontal;
    }

    #left, #right {
        height: 100%;
        border: round $secondary;
        padding: 1;
    }

    #left {
        width: 40;  /* initial width in terminal cells */
    }

    #right {
        width: 1fr; /* will be overridden after first drag, but fine as default */
    }
    """

    def compose(self) -> ComposeResult:
        with Horizontal(id="root"):
            yield Static("LEFT PANE\n\nDrag the divider →", id="left")
            yield Splitter(min_left=12, min_right=12)
            yield Static("RIGHT PANE\n\n← Drag the divider", id="right")


if __name__ == "__main__":
    SplitApp().run()

