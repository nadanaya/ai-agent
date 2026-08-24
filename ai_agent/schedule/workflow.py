from __future__ import annotations

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.common.time import parse_datetime
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.schedule.notifications import build_notification_plans
from ai_agent.schedule.schemas import ScheduleInput
from ai_agent.schedule.service import calculate_schedule_status


def track_schedule(input: dict, *, repo: AiAgentRepository | None = None) -> dict:
    try:
        request = ScheduleInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    now = parse_datetime(request.now)
    updated_tasks = []
    notification_plan = []
    for task in active_repo.list_project_tasks(request.project_id):
        status = calculate_schedule_status(task, now)
        if task.get("schedule_status") != status:
            updated_tasks.append(
                active_repo.update_task_schedule_status(task["id"], status)
            )
        events = build_notification_plans(
            task,
            now,
            status,
            intensity=request.notification_intensity,
            include_lead_alerts=request.include_lead_alerts,
        )
        for event in events:
            notification_plan.append(active_repo.save_notification_plan(event))

    return success(
        {
            "project_id": request.project_id,
            "updated_tasks": updated_tasks,
            "notification_plan": notification_plan,
        }
    )
