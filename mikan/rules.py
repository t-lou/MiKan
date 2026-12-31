"""Task rules: levels, deadlines, colors and validation. No GUI, no files."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, TypedDict

# Step name of tasks that are not shown on the board.
HIDDEN = "hidden"
MAX_STEPS = 20
DEFAULT_STEPS = ("to_start", "in_progress", "in_verification", "finished")

# Level -> (background, text), most important first.
PRIORITY_COLORS: dict[str, tuple[str, str]] = {
    "critical": ("#C62828", "#FFFFFF"),
    "high": ("#EF9A9A", "#7F0000"),
    "normal": ("#E8EEF5", "#263238"),
    "low": ("#A5D6A7", "#1B5E20"),
}
LEVELS = tuple(PRIORITY_COLORS)

# Border colors by deadline urgency.
URGENT_BORDER = "#B71C1C"
SOON_BORDER = "#EF6C00"
SCHEDULED_BORDER = "#78909C"


class Task(TypedDict):
    step: str
    title: str
    text: str
    level: str
    deadline: str


def parse_date(text: str) -> date | None:
    """Parse strict ``YYYY-MM-DD``; ``None`` for anything else."""
    try:
        parsed = date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.isoformat() == text else None


def is_working_day(day: date) -> bool:
    return day.weekday() < 5  # Monday to Friday


def working_days_until(start: date, end: date) -> int:
    """Working days from ``start`` up to, not including, ``end``; -1 if ``end`` is in the past."""
    if start > end:
        return -1
    return sum(is_working_day(start + timedelta(days=n)) for n in range((end - start).days))


def upcoming_working_days(start: date, days: int = 30) -> list[str]:
    """The working days among the next ``days`` calendar days, ``start`` included."""
    candidates = (start + timedelta(days=n) for n in range(days))
    return [day.isoformat() for day in candidates if is_working_day(day)]


def card_colors(task: Task, today: date) -> tuple[str, str, str]:
    """``(background, border, text)`` of a task card."""
    background, foreground = PRIORITY_COLORS[task["level"]]
    deadline = parse_date(task["deadline"])
    left = 9999 if deadline is None else working_days_until(today, deadline)
    if left <= 1:
        border = URGENT_BORDER
    elif left <= 3:
        border = SOON_BORDER
    else:
        border = SCHEDULED_BORDER
    return background, border, foreground


def check_task(task: Any, steps: list[str]) -> None:
    """Raise ``ValueError`` describing the first invalid field."""
    if not isinstance(task, dict):
        raise ValueError("A task must be an object.")
    if task.get("step") != HIDDEN and task.get("step") not in steps:
        raise ValueError(f"Unknown workflow step: {task.get('step')!r}")
    if not isinstance(task.get("title"), str) or not task["title"]:
        raise ValueError("A task title is required.")
    if not isinstance(task.get("text"), str) or not task["text"]:
        raise ValueError("A task description is required.")
    if parse_date(task.get("deadline", "")) is None:
        raise ValueError("Deadline must use the YYYY-MM-DD format.")
    if task.get("level") not in LEVELS:
        raise ValueError("Select a valid task level.")


def check_project(data: Any) -> None:
    """Validate project data as read from JSON (task ids are still strings)."""
    if not isinstance(data, dict):
        raise ValueError("A project must be an object.")
    name, steps, tasks = data.get("name"), data.get("steps"), data.get("tasks")
    if not isinstance(name, str) or not name:
        raise ValueError("The project has no valid name.")
    if not isinstance(steps, list) or not steps or not all(isinstance(s, str) for s in steps):
        raise ValueError("steps must be a non-empty list of names.")
    if not isinstance(tasks, dict):
        raise ValueError("tasks must be an object.")
    for key, task in tasks.items():
        int(key)  # raises ValueError for a bad id
        check_task(task, steps)
