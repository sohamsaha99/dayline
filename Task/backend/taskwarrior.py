from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from utils.errors import BackendError


@dataclass(frozen=True)
class TaskwarriorResult:
    tasks: List[Dict[str, Any]]


class TaskwarriorGateway:
    """
    Taskwarrior shellout gateway.

    ONLY uses:
      - task <filters> export
      - task import
    (Matches Taskwarrior 3rd-party integration guidance: shell out, don't parse .task files.) :contentReference[oaicite:2]{index=2}
    """

    def __init__(self, task_bin: str = "task") -> None:
        self.task_bin = task_bin

    def _ensure_task_exists(self) -> None:
        if shutil.which(self.task_bin) is None:
            raise BackendError(
                f"Taskwarrior executable '{self.task_bin}' not found in PATH. "
                "Install Taskwarrior and ensure `task` is available."
            )

    def export(self, filters: Sequence[str] | None = None) -> TaskwarriorResult:
        self._ensure_task_exists()
        cmd = [self.task_bin]
        if filters:
            cmd.extend(filters)
        cmd.append("export")

        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError as e:
            raise BackendError(f"Failed to execute Taskwarrior: {e}") from e

        if proc.returncode != 0:
            raise BackendError(
                "Taskwarrior export failed.\n"
                f"Command: {' '.join(cmd)}\n"
                f"stderr: {proc.stderr.strip()}"
            )

        stdout = proc.stdout.strip()
        if not stdout:
            return TaskwarriorResult(tasks=[])

        # Taskwarrior export is commonly a JSON array (json.array=on). :contentReference[oaicite:3]{index=3}
        # But some setups may output one JSON object per line; handle both.
        try:
            if stdout.startswith("["):
                data = json.loads(stdout)
                if not isinstance(data, list):
                    raise BackendError("Unexpected Taskwarrior export JSON (expected list).")
                tasks = [obj for obj in data if isinstance(obj, dict)]
            else:
                tasks = []
                for line in stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        tasks.append(obj)
        except json.JSONDecodeError as e:
            raise BackendError(f"Failed to parse Taskwarrior export JSON: {e}") from e

        return TaskwarriorResult(tasks=tasks)

    def import_tasks(self, task_objects: List[Dict[str, Any]]) -> None:
        """
        Import (update) tasks via `task import`.

        We send a JSON array via stdin (Taskwarrior accepts this when json.array is used). :contentReference[oaicite:4]{index=4}
        """
        self._ensure_task_exists()
        cmd = [self.task_bin, "import"]
        payload = json.dumps(task_objects, ensure_ascii=False)

        try:
            proc = subprocess.run(
                cmd,
                input=payload,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError as e:
            raise BackendError(f"Failed to execute Taskwarrior import: {e}") from e

        if proc.returncode != 0:
            raise BackendError(
                "Taskwarrior import failed.\n"
                f"Command: {' '.join(cmd)}\n"
                f"stderr: {proc.stderr.strip()}"
            )

