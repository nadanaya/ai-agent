"""Project data access layer.

Reads/writes the ttakjji application tables directly over PostgreSQL using
psycopg. The connection string comes from ``DATABASE_URL`` (falling back to
``SUPABASE_DB_URL``) so the same code works against a local dev cluster or a
hosted Supabase Postgres instance.
"""

from __future__ import annotations

import json
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row

from ai_agent._utils.env import load_env


load_env()


_PLACEHOLDER_MARKERS = ("YOUR_PROJECT_REF", "YOUR_DB_PASSWORD", "REGION")


def _dsn() -> str:
    dsn = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL 환경변수가 필요합니다. 예: "
            "postgresql://ttakjji:<password>@localhost:5433/ttakjji"
        )
    hit = [marker for marker in _PLACEHOLDER_MARKERS if marker in dsn]
    if hit:
        raise RuntimeError(
            f"DATABASE_URL이 아직 템플릿 예시값입니다 ({', '.join(hit)}). "
            "실제 접속 문자열로 교체하세요."
        )
    return dsn


def _connect() -> psycopg.Connection:
    return psycopg.connect(_dsn(), row_factory=dict_row)


def _rows(conn: psycopg.Connection, sql: str, params: tuple) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _one(conn: psycopg.Connection, sql: str, params: tuple) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def _confidence_score(value) -> float:
    if value is None:
        return 0

    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0

    if score <= 1:
        score *= 100
    return round(max(0, min(score, 100)), 1)


def _optional_score(row: dict, key: str):
    value = row.get(key)
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _contribution_event(row: dict, index: int) -> dict:
    name = row.get("summary") or row.get("activity_type") or row.get("concept_id") or f"Contribution {index}"
    role = row.get("activity_type") or row.get("extraction_kind") or "Contribution"
    score = _confidence_score(row.get("confidence"))

    return {
        "member_id": row.get("contribution_group_id") or row.get("concept_id") or row.get("id") or index,
        "name": str(name),
        "role": str(role),
        "completion_rate": score,
        "deadline_score": score,
        "activity_score": score,
        "peer_score": score,
        "contribution_score": score,
        "summary": row.get("summary"),
        "activity_type": row.get("activity_type"),
        "started_at": str(row.get("started_at")) if row.get("started_at") else None,
        "ended_at": str(row.get("ended_at")) if row.get("ended_at") else None,
    }


def _is_completed(status: object) -> bool:
    return str(status or "").strip().lower() in {"completed", "complete", "done"}


def _stored_project_data(project: dict | None) -> dict:
    if not project:
        return {}

    data = project.get("data")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (TypeError, ValueError):
            return {}
    return data if isinstance(data, dict) else {}


def fetch_project_data(project_id):
    with _connect() as conn:
        proj = _one(
            conn,
            "SELECT name, start_date, end_date, data, status "
            "FROM projects WHERE project_id = %s",
            (project_id,),
        )

        members = _rows(
            conn,
            "SELECT id, member_id, project_id, display_name, name, role, "
            "completion_rate, deadline_score, activity_score, peer_score, contribution_score "
            "FROM project_members WHERE project_id = %s ORDER BY id",
            (project_id,),
        )

        tasks = _rows(
            conn,
            "SELECT id, task_id, project_id, member_id, assignee_member_id, assignee_name_raw, "
            "title, status, schedule_status, is_late, due_at, due_date, completed_at, created_at "
            "FROM project_tasks WHERE project_id = %s ORDER BY id",
            (project_id,),
        )

        risks = _rows(
            conn,
            "SELECT risk_id, project_id, description, severity, resolved, created_at "
            "FROM risks WHERE project_id = %s ORDER BY risk_id",
            (project_id,),
        )

        contribution_rows = _rows(
            conn,
            "SELECT * FROM member_scores WHERE project_id = %s",
            (project_id,),
        )

    stored_data = _stored_project_data(proj)
    stored_project_info = stored_data.get("project_info", {})

    legacy_contributions = {
        row["member_id"]: (
            _optional_score(row, "completion_rate"),
            _optional_score(row, "deadline_score"),
            _optional_score(row, "activity_score"),
            _optional_score(row, "peer_score"),
            _optional_score(row, "final_score"),
        )
        for row in contribution_rows
        if "member_id" in row and row.get("member_id") is not None
    }
    contribution_events = [
        _contribution_event(row, index)
        for index, row in enumerate(contribution_rows, start=1)
        if row.get("member_id") is None
    ]

    stored_members = stored_data.get("members", []) if isinstance(stored_data.get("members"), list) else []
    stored_tasks = stored_data.get("tasks", []) if isinstance(stored_data.get("tasks"), list) else []
    stored_risks = stored_data.get("risk_logs", []) if isinstance(stored_data.get("risk_logs"), list) else []
    source_members = members or stored_members
    source_tasks = tasks or stored_tasks
    normalized_risks = [r["description"] for r in risks if r.get("description")]
    risk_logs = normalized_risks or [str(risk) for risk in stored_risks]

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if _is_completed(t.get("status")))
    late_tasks = sum(1 for t in tasks if t.get("is_late"))
    if not tasks:
        total_tasks = stored_project_info.get("total_tasks", len(source_tasks))
        completed_tasks = stored_project_info.get(
            "completed_tasks",
            sum(1 for t in source_tasks if _is_completed(t.get("status"))),
        )
        late_tasks = stored_project_info.get(
            "late_tasks",
            sum(1 for t in source_tasks if t.get("is_late")),
        )

    payload = {
        "project_info": {
            "name": proj["name"] if proj else stored_project_info.get("name"),
            "start_date": str(proj["start_date"]) if proj and proj.get("start_date") else stored_project_info.get("start_date"),
            "end_date": str(proj["end_date"]) if proj and proj.get("end_date") else stored_project_info.get("end_date"),
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "late_tasks": late_tasks,
        },
        "tasks": [
            {
                "task_id": t.get("task_id") or t.get("id"),
                "member_id": t.get("member_id") or t.get("assigned_to") or t.get("assignee_member_id"),
                "title": t.get("title"),
                "status": t.get("status") or t.get("schedule_status"),
                "is_late": t.get("is_late") or str(t.get("schedule_status") or "").lower() == "overdue",
                "due_date": str(t.get("due_date") or t.get("due_at")) if (t.get("due_date") or t.get("due_at")) else None,
                "completed_at": str(t.get("completed_at")) if t.get("completed_at") else None,
            }
            for t in source_tasks
        ],
        "members": [],
        "contribution_events": contribution_events,
        "risk_logs": risk_logs,
    }

    for m in source_members:
        member_id = m.get("member_id") or m.get("id") or m.get("name")
        contrib = legacy_contributions.get(
            member_id,
            (
                _optional_score(m, "completion_rate"),
                _optional_score(m, "deadline_score"),
                _optional_score(m, "activity_score"),
                _optional_score(m, "peer_score"),
                _optional_score(m, "contribution_score"),
            ),
        )
        payload["members"].append({
            "member_id": member_id,
            "name": m.get("name") or m.get("display_name") or "Unknown",
            "role": m.get("role", "N/A"),
            "completion_rate": contrib[0],
            "deadline_score": contrib[1],
            "activity_score": contrib[2],
            "peer_score": contrib[3],
            "contribution_score": contrib[4],
        })

    if contribution_events and not legacy_contributions:
        payload["members"] = contribution_events

    return payload


def summarize_notifications(project_id: int | str, limit: int = 5) -> dict[str, Any]:
    with _connect() as conn:
        tasks = _rows(
            conn,
            "SELECT id, title FROM project_tasks WHERE project_id = %s",
            (project_id,),
        )
        task_titles = {task["id"]: task.get("title") for task in tasks}
        task_ids = list(task_titles)
        if not task_ids:
            return {"project_id": project_id, "count": 0, "plans": []}

        plans = _rows(
            conn,
            "SELECT id, project_task_id, notification_type, intensity, planned_at, status, metadata "
            "FROM notification_plans WHERE project_task_id = ANY(%s) "
            "ORDER BY planned_at NULLS LAST LIMIT %s",
            (task_ids, limit),
        )

    for plan in plans:
        metadata = plan.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        metadata.setdefault("task_title", task_titles.get(plan.get("project_task_id")))
        plan["metadata"] = metadata
        if plan.get("planned_at") is not None:
            plan["planned_at"] = str(plan["planned_at"])
    return {
        "project_id": project_id,
        "count": len(plans),
        "plans": plans,
    }


def summarize_schedule(project_id: int | str) -> dict[str, Any]:
    payload = fetch_project_data(project_id)
    tasks = payload.get("tasks", [])
    counts: dict[str, int] = {}
    for task in tasks:
        status = str(task.get("status") or "unknown").lower()
        counts[status] = counts.get(status, 0) + 1
    return {
        "project_id": project_id,
        "project_info": payload.get("project_info", {}),
        "task_count": len(tasks),
        "status_counts": counts,
        "late_tasks": [task for task in tasks if task.get("is_late")][:10],
    }


def fetch_project_status(project_id: int) -> str | None:
    with _connect() as conn:
        project = _one(
            conn,
            "SELECT status FROM projects WHERE project_id = %s LIMIT 1",
            (project_id,),
        )
    return project.get("status") if project else None


def update_project_status(project_id: int, status: str) -> dict:
    current_status = fetch_project_status(project_id)
    with _connect() as conn:
        updated = _one(
            conn,
            "UPDATE projects SET status = %s WHERE project_id = %s "
            "RETURNING project_id, name, start_date, end_date, status, data",
            (status, project_id),
        )
        conn.commit()

    if updated is None:
        raise RuntimeError(f"Project {project_id} was not found or could not be updated.")

    return {
        "project_id": project_id,
        "previous_status": current_status,
        "status": status,
        "project": updated,
    }


def complete_project(project_id: int, audit_id: int | str, run_audit_pipeline, report_generator=None) -> dict:
    payload = fetch_project_data(project_id)
    file_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    audit_result = run_audit_pipeline(
        file_bytes,
        str(audit_id),
        report_generator=report_generator,
    )
    update_result = update_project_status(project_id, "completed")

    return {
        "status_update": update_result,
        "audit_result": audit_result,
    }
