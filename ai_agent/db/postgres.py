from __future__ import annotations

import json
from typing import Any

import psycopg
from psycopg.rows import dict_row

from ai_agent.common.config import get_settings
from ai_agent.common.exceptions import AiAgentDatabaseError
from ai_agent.common.time import now_kst


class PostgresRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    @classmethod
    def from_env(cls) -> "PostgresRepository":
        return cls(get_settings().require_database_url())

    def _connect(self):
        try:
            return psycopg.connect(self.database_url, row_factory=dict_row)
        except psycopg.Error as exc:
            raise AiAgentDatabaseError(str(exc)) from exc

    def save_meeting_draft(self, draft: dict[str, Any]) -> dict[str, Any]:
        meeting = draft["meeting_data"]
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO meeting_threads_kny (project_id, external_thread_id, meeting_date, status)
                VALUES (%s, %s, %s, 'draft')
                RETURNING id
                """,
                (draft["project_id"], draft["thread_id"], meeting["meeting_date"]),
            )
            thread_id = cur.fetchone()["id"]
            cur.execute(
                """
                INSERT INTO meeting_summaries_kny
                    (meeting_thread_id, meeting_date, core_topic, summary, raw_payload)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    thread_id,
                    meeting["meeting_date"],
                    meeting["core_topic"],
                    meeting["summary"],
                    json.dumps(
                        {
                            **meeting,
                            "raw_chat": draft.get("raw_chat"),
                            "thread_id": draft.get("thread_id"),
                        },
                        ensure_ascii=False,
                    ),
                ),
            )
            summary_id = cur.fetchone()["id"]
            count = 0
            for item in meeting.get("action_items", []):
                cur.execute(
                    """
                    INSERT INTO meeting_action_items_kny
                        (meeting_summary_id, assignee_name, task_description, deadline_date, rationale)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        summary_id,
                        item["assignee_name"],
                        item["task_description"],
                        item.get("deadline_date"),
                        item["rationale"],
                    ),
                )
                action_item_id = cur.fetchone()["id"]
                cur.execute(
                    """
                    SELECT id
                    FROM project_members_kny
                    WHERE project_id = %s AND display_name = %s
                    LIMIT 1
                    """,
                    (draft["project_id"], item["assignee_name"]),
                )
                member = cur.fetchone()
                cur.execute(
                    """
                    INSERT INTO project_tasks_kny
                        (project_id, source_meeting_task_id, assignee_member_id,
                         assignee_name_raw, title, description, status, due_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'todo', %s)
                    RETURNING id
                    """,
                    (
                        draft["project_id"],
                        action_item_id,
                        member["id"] if member else None,
                        item["assignee_name"],
                        item["task_description"],
                        item["rationale"],
                        item.get("deadline_date"),
                    ),
                )
                task_id = cur.fetchone()["id"]
                cur.execute(
                    """
                    UPDATE meeting_action_items_kny
                    SET project_task_id = %s
                    WHERE id = %s
                    """,
                    (task_id, action_item_id),
                )
                count += 1
            return {"saved_summary_id": summary_id, "saved_task_count": count}

    def list_project_tasks(self, project_id: int | str) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM project_tasks_kny WHERE project_id = %s", (project_id,)
            )
            return list(cur.fetchall())

    def update_task_schedule_status(
        self, task_id: int | str, status: str
    ) -> dict[str, Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                "UPDATE project_tasks_kny SET schedule_status = %s, updated_at = now() WHERE id = %s RETURNING *",
                (status, task_id),
            )
            row = cur.fetchone()
            if row is None:
                raise AiAgentDatabaseError(f"project_task not found: {task_id}")
            return dict(row)

    def save_project_tasks(
        self, project_id: int | str, tasks: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO projects_kny (project_id, name, description)
                VALUES (%s, %s, %s)
                ON CONFLICT (project_id) DO NOTHING
                """,
                (project_id, f"Project {project_id}", "Created by ai_agent data import."),
            )
            for task in tasks:
                metadata = task.get("metadata") or {}
                cur.execute(
                    """
                    SELECT *
                    FROM project_tasks_kny
                    WHERE project_id = %s
                      AND title = %s
                      AND due_at = %s
                    LIMIT 1
                    """,
                    (project_id, task["title"], task.get("due_at")),
                )
                existing = cur.fetchone()

                description = json.dumps(
                    {
                        "description": task.get("description"),
                        "metadata": metadata,
                    },
                    ensure_ascii=False,
                )
                if existing:
                    cur.execute(
                        """
                        UPDATE project_tasks_kny
                        SET title = %s,
                            description = %s,
                            due_at = %s,
                            status = %s,
                            updated_at = now()
                        WHERE id = %s
                        RETURNING *
                        """,
                        (
                            task["title"],
                            description,
                            task.get("due_at"),
                            task.get("status", "todo"),
                            existing["id"],
                        ),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO project_tasks_kny
                            (project_id, title, description, status, due_at, schedule_status)
                        VALUES (%s, %s, %s, %s, %s, 'not_submitted')
                        RETURNING *
                        """,
                        (
                            project_id,
                            task["title"],
                            description,
                            task.get("status", "todo"),
                            task.get("due_at"),
                        ),
                    )
                saved.append(dict(cur.fetchone()))
        return saved

    def cancel_project_tasks_except_source(
        self, project_id: int | str, source: str
    ) -> int:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                UPDATE project_tasks_kny
                SET status = 'cancelled',
                    schedule_status = 'cancelled',
                    updated_at = now()
                WHERE project_id = %s
                  AND status <> 'cancelled'
                  AND COALESCE(description, '') NOT LIKE %s
                """,
                (project_id, f'%"source": "{source}"%'),
            )
            return cur.rowcount or 0

    def save_notification_plan(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            dedupe_key = (event.get("metadata") or {}).get("dedupe_key")
            cur.execute(
                """
                SELECT *
                FROM notification_plans_kny
                WHERE (
                    metadata->>'dedupe_key' = %s
                    OR (project_task_id = %s AND notification_type = %s)
                  )
                ORDER BY id
                LIMIT 1
                """,
                (
                    dedupe_key,
                    event["project_task_id"],
                    event["notification_type"],
                ),
            )
            existing = cur.fetchone()
            if existing:
                if existing.get("status") != "planned":
                    return dict(existing)
                cur.execute(
                    """
                    UPDATE notification_plans_kny
                    SET planned_at = %s,
                        metadata = metadata || %s::jsonb
                    WHERE id = %s
                    RETURNING *
                    """,
                    (
                        event["planned_at"],
                        json.dumps(
                            event.get("metadata", {}),
                            ensure_ascii=False,
                        ),
                        existing["id"],
                    ),
                )
                return dict(cur.fetchone())
            cur.execute(
                """
                INSERT INTO notification_plans_kny
                    (project_task_id, notification_type, intensity, planned_at, metadata)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    event["project_task_id"],
                    event["notification_type"],
                    event["intensity"],
                    event["planned_at"],
                    json.dumps(event.get("metadata", {}), ensure_ascii=False),
                ),
            )
            return dict(cur.fetchone())

    def list_due_notification_plans(
        self, project_id: int | str, now: str, *, limit: int = 20
    ) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT np.*, pt.project_id, pt.title AS task_title
                FROM notification_plans_kny np
                JOIN project_tasks_kny pt ON pt.id = np.project_task_id
                WHERE pt.project_id = %s
                  AND pt.status <> 'cancelled'
                  AND np.status = 'planned'
                  AND np.planned_at <= %s
                ORDER BY np.planned_at
                LIMIT %s
                """,
                (project_id, now, limit),
            )
            return list(cur.fetchall())

    def list_project_notification_plans(
        self, project_id: int | str
    ) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT np.*, pt.project_id, pt.title AS task_title
                FROM notification_plans_kny np
                JOIN project_tasks_kny pt ON pt.id = np.project_task_id
                WHERE pt.project_id = %s
                ORDER BY np.planned_at, np.id
                """,
                (project_id,),
            )
            return list(cur.fetchall())

    def mark_notification_plan_sent(
        self, notification_plan_id: int | str, status: str, metadata: dict[str, Any]
    ) -> dict[str, Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                UPDATE notification_plans_kny
                SET status = %s,
                    metadata = metadata || %s::jsonb
                WHERE id = %s
                RETURNING *
                """,
                (
                    status,
                    json.dumps(metadata, ensure_ascii=False),
                    notification_plan_id,
                ),
            )
            row = cur.fetchone()
            if row is None:
                raise AiAgentDatabaseError(
                    f"notification_plan not found: {notification_plan_id}"
                )
            return dict(row)

    def list_project_members(self, project_id: int | str) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM project_members_kny WHERE project_id = %s", (project_id,)
            )
            return list(cur.fetchall())

    def list_contribution_evidence(self, project_id: int | str) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM contribution_evidence_kny WHERE project_id = %s",
                (project_id,),
            )
            return list(cur.fetchall())

    def list_recent_meeting_sources(
        self, project_id: int | str, *, limit: int = 5
    ) -> list[dict[str, Any]]:
        sources: list[dict[str, Any]] = []
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    ms.id AS summary_id,
                    ms.meeting_thread_id,
                    ms.meeting_date,
                    ms.summary,
                    ms.raw_payload
                FROM meeting_summaries_kny ms
                JOIN meeting_threads_kny mt ON mt.id = ms.meeting_thread_id
                WHERE mt.project_id = %s
                ORDER BY ms.created_at DESC
                LIMIT %s
                """,
                (project_id, limit),
            )
            summaries = list(cur.fetchall())
            for summary in summaries:
                payload = summary.get("raw_payload") or {}
                if isinstance(payload, str):
                    payload = json.loads(payload)
                raw_chat = payload.get("raw_chat")
                if not raw_chat:
                    cur.execute(
                        """
                        SELECT author_display_name, content_raw, sent_at
                        FROM meeting_messages_kny
                        WHERE meeting_thread_id = %s
                        ORDER BY sent_at NULLS LAST, id
                        """,
                        (summary["meeting_thread_id"],),
                    )
                    messages = list(cur.fetchall())
                    raw_chat = "\n".join(
                        _format_meeting_message(message) for message in messages
                    )
                if not raw_chat:
                    cur.execute(
                        """
                        SELECT assignee_name, task_description, deadline_date, rationale
                        FROM meeting_action_items_kny
                        WHERE meeting_summary_id = %s
                        ORDER BY id
                        """,
                        (summary["summary_id"],),
                    )
                    raw_chat = _summary_to_evidence_source(
                        summary,
                        list(cur.fetchall()),
                    )
                if raw_chat:
                    sources.append(
                        {
                            "source_ref": f"meeting_summary:{summary['summary_id']}",
                            "source": "meeting",
                            "raw_chat": raw_chat,
                        }
                    )
        return sources

    def save_virtual_meeting_source(
        self, project_id: int | str, raw_chat: str
    ) -> dict[str, Any]:
        created_at = now_kst()
        meeting_date = created_at.date().isoformat()
        payload = {
            "raw_chat": raw_chat,
            "generated": True,
            "source": "project_tasks",
        }
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO meeting_threads_kny
                    (project_id, external_thread_id, meeting_date, title, status)
                VALUES (%s, %s, %s, %s, 'draft')
                RETURNING id
                """,
                (
                    project_id,
                    f"virtual-evidence-{created_at.isoformat()}",
                    meeting_date,
                    "Virtual contribution evidence source",
                ),
            )
            thread_id = cur.fetchone()["id"]
            cur.execute(
                """
                INSERT INTO meeting_summaries_kny
                    (meeting_thread_id, meeting_date, core_topic, summary, raw_payload)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    thread_id,
                    meeting_date,
                    "Virtual contribution evidence source",
                    "Generated from stored project task data.",
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            summary_id = cur.fetchone()["id"]
        return {"saved_summary_id": summary_id, "saved_task_count": 0}

    def save_contribution_evidence(
        self, project_id: int | str, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            for item in evidence:
                cur.execute(
                    """
                    INSERT INTO contribution_evidence_kny
                        (project_id, member_id, source_type, source_ref, summary,
                         confidence, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        project_id,
                        item.get("member_id"),
                        item["source_type"],
                        item.get("source_ref"),
                        item["summary"],
                        item.get("confidence", 1.0),
                        json.dumps(item.get("metadata", {}), ensure_ascii=False),
                    ),
                )
                saved.append(dict(cur.fetchone()))
        return saved

    def save_scoring_run(self, run: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scoring_runs_kny (project_id, policy_name, policy_version, status, metadata, completed_at)
                VALUES (%s, %s, %s, %s, %s, now())
                RETURNING *
                """,
                (
                    run["project_id"],
                    run["policy_name"],
                    run["policy_version"],
                    run.get("status", "completed"),
                    json.dumps(run.get("metadata", {}), ensure_ascii=False),
                ),
            )
            return dict(cur.fetchone())
    def save_member_scores(
        self, project_id: int | str, scores: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            for score in scores:
                cur.execute(
                    """
                    INSERT INTO member_scores_kny
                        (scoring_run_id, project_id, member_id, score, completed_task_share,
                         on_time_task_share, evidence_share, rationale)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        score["scoring_run_id"],
                        project_id,
                        score["member_id"],
                        score["score"],
                        score["completed_task_share"],
                        score["on_time_task_share"],
                        score["evidence_share"],
                        json.dumps(score.get("rationale", {}), ensure_ascii=False),
                    ),
                )
                saved.append(dict(cur.fetchone()))
        return saved

    def fetch_reporting_payload(self, project_id: int | str) -> dict[str, Any]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM projects_kny WHERE project_id = %s", (project_id,)
            )
            project = dict(cur.fetchone() or {"project_id": project_id})
            cur.execute(
                """
                SELECT *
                FROM scoring_runs_kny
                WHERE project_id = %s
                ORDER BY completed_at DESC NULLS LAST, started_at DESC
                LIMIT 1
                """,
                (project_id,),
            )
            latest_scoring_run = cur.fetchone()
            if latest_scoring_run:
                cur.execute(
                    """
                    SELECT *
                    FROM member_scores_kny
                    WHERE project_id = %s AND scoring_run_id = %s
                    ORDER BY score DESC
                    """,
                    (project_id, latest_scoring_run["id"]),
                )
                latest_scores = list(cur.fetchall())
            else:
                latest_scores = []
        project.setdefault("id", project.get("project_id", project_id))
        return {
            "project": project,
            "members": self.list_project_members(project_id),
            "tasks": self.list_project_tasks(project_id),
            "notification_plans": self.list_project_notification_plans(project_id),
            "evidence": self.list_contribution_evidence(project_id),
            "latest_scores": latest_scores,
            "latest_scoring_run": dict(latest_scoring_run)
            if latest_scoring_run
            else None,
        }

    def save_project_report(self, report: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO project_reports_kny (project_id, scoring_run_id, report_markdown, pdf_path, metadata)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    report["project_id"],
                    report.get("scoring_run_id"),
                    report["report_markdown"],
                    report.get("pdf_path"),
                    json.dumps(report.get("metadata", {}), ensure_ascii=False),
                ),
            )
            return dict(cur.fetchone())


def _format_meeting_message(message: dict[str, Any]) -> str:
    actor = message.get("author_display_name") or "unknown"
    content = message.get("content_raw") or ""
    sent_at = message.get("sent_at")
    if sent_at:
        return f"[{sent_at}] {actor}: {content}"
    return f"{actor}: {content}"


def _summary_to_evidence_source(
    summary: dict[str, Any], action_items: list[dict[str, Any]]
) -> str:
    lines = [f"회의요약: {summary.get('summary') or ''}"]
    for item in action_items:
        deadline = item.get("deadline_date") or "마감일 미정"
        lines.append(
            f"{item.get('assignee_name') or 'unknown'}: "
            f"{item.get('task_description') or ''} 담당 마감 {deadline}. "
            f"{item.get('rationale') or ''}"
        )
    return "\n".join(line for line in lines if line.strip())
