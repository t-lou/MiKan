"""Projects on disk: one JSON file (``<name>.prj``) per project."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from mikan import rules

EXT = ".prj"
FORBIDDEN_IN_NAMES = '/\\:*?"<>|'


def list_projects(folder: Path) -> list[str]:
    return sorted((path.stem for path in folder.glob(f"*{EXT}") if path.is_file()), key=str.casefold)


def _write(path: Path, text: str) -> None:
    """Replace the file in one step, so a crash cannot leave half a project."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _parse(text: str) -> dict[str, Any]:
    data = json.loads(text)
    rules.check_project(data)
    data["tasks"] = {int(key): task for key, task in data["tasks"].items()}
    return data


def create_project(folder: Path, name: str, steps: list[str]) -> None:
    name = name.strip()
    if not name or name.startswith(".") or any(c in name for c in FORBIDDEN_IN_NAMES):
        raise ValueError(f"A project name must not be empty, start with a dot or contain {FORBIDDEN_IN_NAMES}")
    steps = list(dict.fromkeys(s.strip() for s in steps if s.strip() and s.strip() != rules.HIDDEN))
    if not 1 <= len(steps) <= rules.MAX_STEPS:
        raise ValueError(f"Define between 1 and {rules.MAX_STEPS} workflow steps.")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + EXT)
    if path.exists():
        raise ValueError("A project with that name already exists.")
    _write(path, json.dumps({"name": name, "steps": steps, "tasks": {}}, indent=1))


class Project:
    """One loaded project. Changes stay in memory until ``save``."""

    def __init__(self, path: Path) -> None:
        """Raises ``OSError`` or ``ValueError`` (also for invalid JSON)."""
        self.path = path
        self.name = path.stem
        self.data = _parse(path.read_text(encoding="utf-8"))

    @property
    def steps(self) -> list[str]:
        return list(self.data["steps"])

    def tasks_in(self, step: str) -> dict[int, rules.Task]:
        return {idx: task for idx, task in self.data["tasks"].items() if task["step"] == step}

    def put_task(self, idx: int | None, task: rules.Task) -> None:
        """Add (``idx=None``) or replace a task."""
        rules.check_task(task, self.steps)
        if idx is None:
            idx = max(self.data["tasks"], default=-1) + 1
        self.data["tasks"][idx] = task

    def to_json(self) -> str:
        return json.dumps(self.data, indent=1)

    def replace(self, text: str) -> None:
        """Take over edited JSON; raises ``ValueError`` and keeps the old data if it is invalid."""
        self.data = _parse(text)

    def saved_text(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def is_dirty(self) -> bool:
        """True if memory and file differ in content (formatting does not count)."""
        try:
            return json.loads(self.saved_text()) != json.loads(self.to_json())
        except (OSError, ValueError):
            return True

    def save(self) -> None:
        _write(self.path, self.to_json())

    def backup(self) -> Path:
        path = self.path.with_name(f"{self.path.name}.{datetime.now():%Y%m%d%H%M%S}.back")
        _write(path, self.to_json())
        return path

    def delete(self) -> None:
        """Remove the project file; backups stay."""
        self.path.unlink()
