from __future__ import annotations

from datetime import datetime
from typing import Any

from ai_agent.common.time import parse_datetime


def calculate_schedule_status(task: dict[str, Any], now: datetime) -> str:
    task_status = task.get("status")
    if task_status == "blocked":
        return "blocked"
    if task_status == "cancelled":
        return "cancelled"

    due_at = task.get("due_at")
    completed_at = task.get("completed_at")
    due = parse_datetime(due_at) if isinstance(due_at, str) else due_at
    completed = (
        parse_datetime(completed_at) if isinstance(completed_at, str) else completed_at
    )

    if completed and due:
        if completed < due:
            return "early"
        if completed.date() == due.date():
            return "on_time"
        return "late"
    if task_status == "done":
        return "on_time"
    if due and now > due:
        return "overdue"
    return "not_submitted"
