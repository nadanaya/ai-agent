from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any


class FakeRepository:
    def __init__(
        self,
        *,
        members: list[dict[str, Any]] | None = None,
        tasks: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        project: dict[str, Any] | None = None,
    ) -> None:
        self.members = (
            deepcopy(members)
            if members is not None
            else [{"id": "member-1", "display_name": "미정", "role": "member"}]
        )
        self.tasks = (
            deepcopy(tasks)
            if tasks is not None
            else [
                {
                    "id": "task-1",
                    "project_id": 1,
                    "assignee_member_id": "member-1",
                    "title": "샘플 작업",
                    "status": "todo",
                    "due_at": None,
                    "completed_at": None,
                    "schedule_status": "not_submitted",
                }
            ]
        )
        self.evidence = deepcopy(evidence) if evidence is not None else []
        self.project = (
            deepcopy(project)
            if project is not None
            else {"id": 1, "name": "AI Agent 프로젝트"}
        )
        self.meeting_drafts: list[dict[str, Any]] = []
        self.notification_plans: list[dict[str, Any]] = []
        self.scoring_runs: list[dict[str, Any]] = []
        self.member_scores: list[dict[str, Any]] = []
        self.reports: list[dict[str, Any]] = []

    def save_meeting_draft(self, draft: dict[str, Any]) -> dict[str, Any]:
        saved = deepcopy(draft)
        saved["summary_id"] = f"summary-{len(self.meeting_drafts) + 1}"
        saved["saved_task_count"] = len(
            saved.get("meeting_data", {}).get("action_items", [])
        )
        self.meeting_drafts.append(saved)
        return {
            "saved_summary_id": saved["summary_id"],
            "saved_task_count": saved["saved_task_count"],
        }

    def list_project_tasks(self, project_id: int | str) -> list[dict[str, Any]]:
        return [
            deepcopy(task)
            for task in self.tasks
            if str(task.get("project_id", project_id)) == str(project_id)
        ]

    def update_task_schedule_status(
        self, task_id: int | str, status: str
    ) -> dict[str, Any]:
        for task in self.tasks:
            if str(task.get("id")) == str(task_id):
                task["schedule_status"] = status
                task["updated_at"] = datetime.now().isoformat()
                return deepcopy(task)
        updated = {"id": task_id, "schedule_status": status}
        self.tasks.append(updated)
        return deepcopy(updated)

    def save_project_tasks(
        self, project_id: int | str, tasks: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved = []
        for task in tasks:
            source_ref = (task.get("metadata") or {}).get("source_ref")
            existing = None
            if source_ref:
                for stored in self.tasks:
                    if (
                        str(stored.get("project_id", project_id)) == str(project_id)
                        and (stored.get("metadata") or {}).get("source_ref") == source_ref
                    ):
                        existing = stored
                        break
            if existing is None:
                existing = deepcopy(task)
                existing.setdefault("id", f"task-{len(self.tasks) + 1}")
                existing["project_id"] = project_id
                existing.setdefault("status", "todo")
                existing.setdefault("schedule_status", "not_submitted")
                self.tasks.append(existing)
            else:
                existing.update(deepcopy(task))
                existing["project_id"] = project_id
            saved.append(deepcopy(existing))
        return saved

    def cancel_project_tasks_except_source(
        self, project_id: int | str, source: str
    ) -> int:
        count = 0
        for task in self.tasks:
            if str(task.get("project_id", project_id)) != str(project_id):
                continue
            if (task.get("metadata") or {}).get("source") == source:
                continue
            task["status"] = "cancelled"
            task["schedule_status"] = "cancelled"
            count += 1
        return count

    def save_notification_plan(self, event: dict[str, Any]) -> dict[str, Any]:
        dedupe_key = (event.get("metadata") or {}).get("dedupe_key")
        for plan in self.notification_plans:
            same_dedupe_key = (
                dedupe_key
                and (plan.get("metadata") or {}).get("dedupe_key") == dedupe_key
            )
            same_task_notification = (
                str(plan.get("project_task_id")) == str(event.get("project_task_id"))
                and plan.get("notification_type") == event.get("notification_type")
            )
            if not same_dedupe_key and not same_task_notification:
                continue
            if plan.get("status", "planned") != "planned":
                return deepcopy(plan)
            plan["planned_at"] = event["planned_at"]
            plan["metadata"] = (plan.get("metadata") or {}) | (
                event.get("metadata") or {}
            )
            return deepcopy(plan)
        saved = deepcopy(event)
        saved["id"] = f"notification-{len(self.notification_plans) + 1}"
        saved.setdefault("status", "planned")
        self.notification_plans.append(saved)
        return saved

    def list_due_notification_plans(
        self, project_id: int | str, now: str, *, limit: int = 20
    ) -> list[dict[str, Any]]:
        return [
            deepcopy(plan)
            for plan in self.notification_plans
            if plan.get("status", "planned") == "planned"
            and str(plan.get("project_id", project_id)) == str(project_id)
            and not self._is_cancelled_task(plan.get("project_task_id"))
            and str(plan.get("planned_at")) <= now
        ][:limit]

    def _is_cancelled_task(self, task_id: Any) -> bool:
        for task in self.tasks:
            if str(task.get("id")) == str(task_id):
                return task.get("status") == "cancelled"
        return False

    def list_project_notification_plans(
        self, project_id: int | str
    ) -> list[dict[str, Any]]:
        task_ids = {
            str(task.get("id"))
            for task in self.tasks
            if str(task.get("project_id", project_id)) == str(project_id)
        }
        plans = [
            plan
            for plan in self.notification_plans
            if (
                plan.get("project_id") is not None
                and str(plan.get("project_id")) == str(project_id)
            )
            or str(plan.get("project_task_id")) in task_ids
        ]
        return deepcopy(plans)

    def mark_notification_plan_sent(
        self, notification_plan_id: int | str, status: str, metadata: dict[str, Any]
    ) -> dict[str, Any]:
        for plan in self.notification_plans:
            if str(plan.get("id")) == str(notification_plan_id):
                plan["status"] = status
                plan["metadata"] = (plan.get("metadata") or {}) | metadata
                return deepcopy(plan)
        updated = {"id": notification_plan_id, "status": status, "metadata": metadata}
        self.notification_plans.append(updated)
        return deepcopy(updated)

    def list_project_members(self, project_id: int | str) -> list[dict[str, Any]]:
        return deepcopy(self.members)

    def list_contribution_evidence(self, project_id: int | str) -> list[dict[str, Any]]:
        return [
            deepcopy(item)
            for item in self.evidence
            if str(item.get("project_id", project_id)) == str(project_id)
        ]

    def list_recent_meeting_sources(
        self, project_id: int | str, *, limit: int = 5
    ) -> list[dict[str, Any]]:
        sources = []
        for draft in reversed(self.meeting_drafts):
            if str(draft.get("project_id")) != str(project_id):
                continue
            raw_chat = draft.get("raw_chat")
            if raw_chat:
                sources.append(
                    {
                        "source_ref": f"meeting:{draft.get('summary_id')}",
                        "source": "meeting",
                        "raw_chat": raw_chat,
                    }
                )
        return deepcopy(sources[:limit])

    def save_virtual_meeting_source(
        self, project_id: int | str, raw_chat: str
    ) -> dict[str, Any]:
        return self.save_meeting_draft(
            {
                "project_id": project_id,
                "thread_id": f"virtual-evidence-{len(self.meeting_drafts) + 1}",
                "raw_chat": raw_chat,
                "meeting_data": {
                    "meeting_date": datetime.now().date().isoformat(),
                    "core_topic": "Virtual contribution evidence source",
                    "summary": "Generated from stored project data.",
                    "action_items": [],
                },
            }
        )

    def save_contribution_evidence(
        self, project_id: int | str, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved = []
        for item in evidence:
            record = deepcopy(item) | {
                "id": f"evidence-{len(self.evidence) + len(saved) + 1}",
                "project_id": project_id,
            }
            saved.append(record)
        self.evidence.extend(saved)
        return deepcopy(saved)

    def save_scoring_run(self, run: dict[str, Any]) -> dict[str, Any]:
        saved = deepcopy(run)
        saved["id"] = f"scoring-run-{len(self.scoring_runs) + 1}"
        self.scoring_runs.append(saved)
        return saved

    def save_member_scores(
        self, project_id: int | str, scores: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved = deepcopy(scores)
        self.member_scores.extend(saved)
        return saved

    def fetch_reporting_payload(self, project_id: int | str) -> dict[str, Any]:
        return {
            "project": deepcopy(self.project) | {"id": project_id},
            "members": deepcopy(self.members),
            "tasks": self.list_project_tasks(project_id),
            "notification_plans": self.list_project_notification_plans(project_id),
            "evidence": self.list_contribution_evidence(project_id),
            "latest_scores": deepcopy(self.member_scores),
            "latest_scoring_run": deepcopy(self.scoring_runs[-1])
            if self.scoring_runs
            else None,
        }

    def save_project_report(self, report: dict[str, Any]) -> dict[str, Any]:
        saved = deepcopy(report)
        saved["id"] = f"report-{len(self.reports) + 1}"
        self.reports.append(saved)
        return saved
