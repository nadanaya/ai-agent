from __future__ import annotations

from typing import Any, Protocol


class AiAgentRepository(Protocol):
    def save_meeting_draft(self, draft: dict[str, Any]) -> dict[str, Any]: ...

    def list_project_tasks(self, project_id: int | str) -> list[dict[str, Any]]: ...

    def update_task_schedule_status(
        self, task_id: int | str, status: str
    ) -> dict[str, Any]: ...

    def save_project_tasks(
        self, project_id: int | str, tasks: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...

    def cancel_project_tasks_except_source(
        self, project_id: int | str, source: str
    ) -> int: ...

    def save_notification_plan(self, event: dict[str, Any]) -> dict[str, Any]: ...

    def list_due_notification_plans(
        self, project_id: int | str, now: str, *, limit: int = 20
    ) -> list[dict[str, Any]]: ...

    def list_project_notification_plans(
        self, project_id: int | str
    ) -> list[dict[str, Any]]: ...

    def mark_notification_plan_sent(
        self, notification_plan_id: int | str, status: str, metadata: dict[str, Any]
    ) -> dict[str, Any]: ...

    def list_project_members(self, project_id: int | str) -> list[dict[str, Any]]: ...

    def list_contribution_evidence(
        self, project_id: int | str
    ) -> list[dict[str, Any]]: ...

    def list_recent_meeting_sources(
        self, project_id: int | str, *, limit: int = 5
    ) -> list[dict[str, Any]]: ...

    def save_virtual_meeting_source(
        self, project_id: int | str, raw_chat: str
    ) -> dict[str, Any]: ...

    def save_contribution_evidence(
        self, project_id: int | str, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...

    def save_scoring_run(self, run: dict[str, Any]) -> dict[str, Any]: ...

    def save_member_scores(
        self, project_id: int | str, scores: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...

    def fetch_reporting_payload(self, project_id: int | str) -> dict[str, Any]: ...

    def save_project_report(self, report: dict[str, Any]) -> dict[str, Any]: ...
