from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.common.time import KST, parse_datetime
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.schedule.notifications import format_notification_message
from ai_agent.schedule.schemas import NotificationDispatchInput


def dispatch_due_notifications(
    input: dict[str, Any],
    *,
    repo: AiAgentRepository | None = None,
    send: Callable[[dict[str, Any], str], Any] | None = None,
) -> dict[str, Any]:
    try:
        request = NotificationDispatchInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    now = parse_datetime(request.now)
    created_plan_count = 0
    if request.create_if_missing:
        from ai_agent.schedule.workflow import track_schedule

        before_count = len(active_repo.list_project_notification_plans(request.project_id))
        scheduled = track_schedule(
            {"project_id": request.project_id, "now": now.isoformat()},
            repo=active_repo,
        )
        after_count = len(active_repo.list_project_notification_plans(request.project_id))
        created_plan_count = max(after_count - before_count, 0)
        if scheduled.get("status") == "failed":
            return scheduled
    due_plans = active_repo.list_due_notification_plans(
        request.project_id,
        now.isoformat(),
        limit=request.limit,
    )
    dispatch_mode = "due"
    plans = due_plans
    if not plans:
        dispatch_mode = "next"
        plans = _next_planned_plans(
            active_repo.list_project_notification_plans(request.project_id),
            now=now,
            limit=request.limit,
        )
    dispatched = []
    skipped = []
    seen_keys: set[str] = set()
    for plan in plans:
        dispatch_key = _dispatch_key(plan)
        if dispatch_key in seen_keys:
            skipped.append(
                active_repo.mark_notification_plan_sent(
                    plan["id"],
                    "skipped",
                    {"skip_reason": "duplicate_notification_plan"},
                )
            )
            continue
        if not _should_dispatch_plan(plan):
            skipped.append(
                active_repo.mark_notification_plan_sent(
                    plan["id"],
                    "skipped",
                    {"skip_reason": "obsolete_schedule_status"},
                )
            )
            continue
        seen_keys.add(dispatch_key)
        message = format_notification_message(plan)
        if send:
            send(plan, message)
        dispatched.append(
            active_repo.mark_notification_plan_sent(
                plan["id"],
                "sent",
                {"message": message},
            )
        )

    next_notifications = _next_planned_notifications(
        active_repo.list_project_notification_plans(request.project_id),
        now=now,
        limit=5,
    )
    return success(
        {
            "project_id": request.project_id,
            "created_plan_count": created_plan_count,
            "dispatched_count": len(dispatched),
            "skipped_count": len(skipped),
            "dispatch_mode": dispatch_mode,
            "dispatched_notifications": dispatched,
            "skipped_notifications": skipped,
            "next_notifications": next_notifications,
        }
    )


def _should_dispatch_plan(plan: dict[str, Any]) -> bool:
    metadata = plan.get("metadata") or {}
    schedule_status = metadata.get("schedule_status")
    if schedule_status in {"early", "on_time", "late", "done", "cancelled"}:
        return False
    if schedule_status == "overdue" and plan.get("notification_type") in {
        "schedule_status",
        "d_plus_1",
    }:
        return False
    return True


def _dispatch_key(plan: dict[str, Any]) -> str:
    metadata = plan.get("metadata") or {}
    return (
        metadata.get("dedupe_key")
        or f"{plan.get('project_task_id')}:{plan.get('notification_type')}:"
        f"{metadata.get('due_at')}:{metadata.get('schedule_status')}"
    )


def _next_planned_notifications(
    plans: list[dict[str, Any]], *, now: datetime, limit: int
) -> list[dict[str, Any]]:
    next_plans = _next_planned_plans(plans, now=now, limit=limit)
    return [_notification_summary(plan) for plan in next_plans]


def _next_planned_plans(
    plans: list[dict[str, Any]], *, now: datetime, limit: int
) -> list[dict[str, Any]]:
    upcoming = []
    for plan in plans:
        if plan.get("status", "planned") != "planned":
            continue
        if not _should_dispatch_plan(plan):
            continue
        planned_at = _planned_at(plan)
        if planned_at is None or planned_at <= now:
            continue
        upcoming.append((planned_at, plan))

    return [plan for _, plan in sorted(upcoming, key=lambda item: item[0])[:limit]]


def _notification_summary(plan: dict[str, Any]) -> dict[str, Any]:
    planned_at = _planned_at(plan)
    return {
        "id": plan.get("id"),
        "project_task_id": plan.get("project_task_id"),
        "notification_type": plan.get("notification_type"),
        "planned_at": planned_at.isoformat() if planned_at else plan.get("planned_at"),
        "task_title": plan.get("task_title")
        or (plan.get("metadata") or {}).get("task_title"),
    }


def _planned_at(plan: dict[str, Any]) -> datetime | None:
    value = plan.get("planned_at")
    if value is None:
        return None
    if isinstance(value, datetime):
        planned_at = value
    else:
        return parse_datetime(str(value))
    if planned_at.tzinfo is None:
        planned_at = planned_at.replace(tzinfo=KST)
    return planned_at.astimezone(KST)
