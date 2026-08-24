from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ai_agent.common.time import KST, parse_datetime


MILESTONES_BY_INTENSITY: dict[str, tuple[tuple[str, int], ...]] = {
    "quiet": (("d_3", -3), ("d_day", 0)),
    "normal": (("d_3", -3), ("d_1", -1), ("d_day", 0)),
    "strong": (
        ("d_7", -7),
        ("d_3", -3),
        ("d_1", -1),
        ("d_day", 0),
        ("d_plus_2", 2),
        ("d_plus_7", 7),
    ),
}
OVERDUE_MILESTONES = {"d_plus_2", "d_plus_7"}


def build_notification_plans(
    task: dict[str, Any],
    now: datetime,
    status: str,
    *,
    intensity: str = "normal",
    include_lead_alerts: bool = True,
) -> list[dict[str, Any]]:
    due_at = task.get("due_at")
    if due_at is None:
        return []

    due = parse_datetime(due_at) if isinstance(due_at, str) else due_at
    if due.tzinfo is None:
        due = due.replace(tzinfo=KST)
    if status in {"early", "on_time", "late", "done", "cancelled"}:
        return []

    milestones = MILESTONES_BY_INTENSITY.get(intensity, MILESTONES_BY_INTENSITY["normal"])
    if status == "overdue":
        existing_types = {notification_type for notification_type, _ in milestones}
        milestones = milestones + tuple(
            item
            for item in MILESTONES_BY_INTENSITY["strong"]
            if item[0] in OVERDUE_MILESTONES and item[0] not in existing_types
        )
    plans = []
    for notification_type, offset in milestones:
        planned_at = _trigger_datetime(due, offset)
        if not _should_plan_milestone(notification_type, planned_at, now, status):
            continue
        days_overdue = max(0, (now.date() - due.date()).days)
        plans.append(
            _plan(
                task,
                notification_type=notification_type,
                intensity=_milestone_intensity(notification_type, intensity),
                planned_at=planned_at,
                metadata={
                    "schedule_status": status,
                    "due_at": due.isoformat(),
                    "days_overdue": days_overdue,
                    "audience": _audience_for(notification_type, include_lead_alerts),
                },
            )
        )
    return plans


def format_notification_message(plan: dict[str, Any]) -> str:
    metadata = plan.get("metadata") or {}
    task_title = metadata.get("task_title") or plan.get("task_title") or "작업"
    due_at = metadata.get("due_at", "마감일 미정")
    schedule_status = metadata.get("schedule_status", "unknown")
    notification_type = plan.get("notification_type", "schedule")
    intensity = plan.get("intensity", "normal")
    overdue_line = ""
    if notification_type in OVERDUE_MILESTONES:
        days = _days_from_notification_type(notification_type, metadata)
        overdue_line = f"\n- 경과: +{days}일 초과되었습니다."
    return (
        f"[{notification_type}/{intensity}] {task_title}\n"
        f"- 마감: {due_at}\n"
        f"- 상태: {schedule_status}"
        f"{overdue_line}"
    )


def _plan(
    task: dict[str, Any],
    *,
    notification_type: str,
    intensity: str,
    planned_at: datetime,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    dedupe_key = (
        f"{task['id']}:{notification_type}:{metadata.get('due_at')}:"
        f"{metadata.get('schedule_status')}"
    )
    return {
        "project_task_id": task["id"],
        "task_id": task["id"],
        "notification_type": notification_type,
        "intensity": intensity,
        "planned_at": planned_at.isoformat(),
        "metadata": metadata | {"task_title": task.get("title"), "dedupe_key": dedupe_key},
    }


def _trigger_datetime(deadline: datetime, day_offset: int) -> datetime:
    trigger_date = deadline.astimezone(KST).date() + timedelta(days=day_offset)
    return datetime(
        trigger_date.year,
        trigger_date.month,
        trigger_date.day,
        hour=9,
        minute=0,
        second=0,
        tzinfo=KST,
    )


def _milestone_intensity(milestone: str, default: str) -> str:
    if milestone in {"d_day", "d_plus_2", "d_plus_7"}:
        return "strong"
    if milestone == "d_1":
        return "normal" if default == "quiet" else default
    return default


def _audience_for(milestone: str, include_lead_alerts: bool) -> str:
    if include_lead_alerts and milestone in {"d_day", "d_plus_2", "d_plus_7"}:
        return "lead"
    return "assignee"


def _days_from_notification_type(
    notification_type: str, metadata: dict[str, Any]
) -> int:
    if notification_type == "d_plus_2":
        return 2
    if notification_type == "d_plus_7":
        return 7
    return int(metadata.get("days_overdue") or 0)


def _should_plan_milestone(
    milestone: str, planned_at: datetime, now: datetime, status: str
) -> bool:
    if status in {"done", "cancelled", "early", "on_time", "late"}:
        return False
    if status == "overdue":
        return milestone in OVERDUE_MILESTONES and planned_at <= now
    return planned_at > now
