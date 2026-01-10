# Textual Taskwarrior TUI (To-Do module v1)

A TickTick-like TUI frontend built with **Textual**, using **Taskwarrior** as the backend.

**Data flow (strict):**
- Read: `task export` (optionally with filters)
- Write: `task import` (JSON back into Taskwarrior)

This follows Taskwarrior’s recommended 3rd-party integration approach (shell out, don’t parse `.task` files).  
See Taskwarrior docs for `export`, JSON format, and 3rd-party guidelines.

## Requirements

- Python 3.10+
- Taskwarrior installed (`task` in PATH)
- Textual installed

Install Textual:

```bash
pip install textual

