from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Static, DataTable


class TwoColumnTableApp(App):
    CSS = """
    Screen {
        layout: vertical;
    }

    #main {
        height: 1fr;
    }

    /* Left & right panels */
    #left {
        width: 35%;
        border: round $primary;
        padding: 1;
    }

    #right {
        width: 65%;
        border: round $accent;
        padding: 1;
    }

    /* Make the table fill the right panel */
    #table {
        height: 100%;
        width: 100%;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield Static("Left panel\n\nPut controls / filters / navigation here.")
            with Vertical(id="right"):
                yield DataTable(id="table")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#table", DataTable)

        # Define columns
        table.add_columns("ID", "Name", "Score")

        # Add some rows
        table.add_rows(
                [
                    ("1", "Alice", "92"),
                    ("2", "Bob", "87"),
                    ("3", "Charlie", "95"),
                    ]
                )

        # Optional niceties
        table.zebra_stripes = True
        table.cursor_type = "row"


if __name__ == "__main__":
    TwoColumnTableApp().run()

