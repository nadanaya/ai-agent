from supabase import create_client, Client
import os
import json

from ai_agent._utils.env import load_env


load_env()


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


def get_supabase_client() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL 또는 SUPABASE_PUBLISHABLE_KEY 환경변수가 필요합니다.")
    if "your-project.supabase.co" in url:
        raise RuntimeError(
            "SUPABASE_URL is still set to the example value. "
            "Replace it with your real Supabase project URL, like https://<project-ref>.supabase.co."
        )
    return create_client(url, key)


def _select_project_rows(
    supabase: Client,
    table_name: str,
    columns: str,
    project_id: int | str,
    fallback_columns: str | None = None,
) -> list[dict]:
    try:
        response = (
            supabase.table(table_name)
            .select(columns)
            .eq("project_id", project_id)
            .execute()
        )
    except Exception:
        if fallback_columns is None:
            raise

        try:
            response = (
                supabase.table(table_name)
                .select(fallback_columns)
                .eq("project_id", project_id)
                .execute()
            )
        except Exception as fallback_exc:
            raise RuntimeError(
                f"Could not read {table_name} for project {project_id}. "
                f"Tried columns `{columns}` and fallback `{fallback_columns}`."
            ) from fallback_exc

    return response.data if response.data else []


def _is_completed(status: object) -> bool:
    return str(status or "").strip().lower() in {"completed", "complete", "done"}


def _stored_project_data(project: dict | None) -> dict:
    if not project:
        return {}

    data = project.get("data")
    return data if isinstance(data, dict) else {}


def fetch_project_data(project_id):
    supabase = get_supabase_client()

    # 프로젝트 정보
    proj_resp = (
        supabase.table("projects")
        .select("name, start_date, end_date, data")
        .eq("project_id", project_id)
        .execute()
    )
    proj = proj_resp.data[0] if proj_resp.data else None
    stored_data = _stored_project_data(proj)
    stored_project_info = stored_data.get("project_info", {})

    # 멤버
    members = _select_project_rows(
        supabase,
        "members",
        "member_id, project_id, name, role",
        project_id,
    )

    # 일정
    tasks = _select_project_rows(
        supabase,
        "tasks",
        "task_id, project_id, member_id, title, status, is_late, due_date, completed_at, created_at",
        project_id,
        fallback_columns="task_id, project_id, assigned_to, status, is_late",
    )

    # 리스크
    risks = _select_project_rows(
        supabase,
        "risks",
        "risk_id, project_id, description, severity, resolved, created_at",
        project_id,
        fallback_columns="risk_id, project_id, description, resolved",
    )

    # 기여도
    contrib_resp = supabase.table("contributions").select("*").eq("project_id", project_id).execute()
    contribution_rows = contrib_resp.data if contrib_resp.data else []
    legacy_contributions = {
        row["member_id"]: (
            _optional_score(row, "completion_rate"),
            _optional_score(row, "deadline_score"),
            _optional_score(row, "activity_score"),
            _optional_score(row, "peer_score"),
            _optional_score(row, "final_score"),
        )
        for row in contribution_rows
        if "member_id" in row
    }
    contribution_events = [
        _contribution_event(row, index)
        for index, row in enumerate(contribution_rows, start=1)
        if "member_id" not in row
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
            "start_date": str(proj["start_date"]) if proj else stored_project_info.get("start_date"),
            "end_date": str(proj["end_date"]) if proj else stored_project_info.get("end_date"),
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "late_tasks": late_tasks,
        },
        "tasks": [
            {
                "task_id": t.get("task_id"),
                "member_id": t.get("member_id") or t.get("assigned_to"),
                "title": t.get("title"),
                "status": t.get("status"),
                "is_late": t.get("is_late"),
                "due_date": str(t.get("due_date")) if t.get("due_date") else None,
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
            "name": m.get("name", "Unknown"),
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


def fetch_project_status(project_id: int) -> str | None:
    supabase = get_supabase_client()
    response = (
        supabase.table("projects")
        .select("status")
        .eq("project_id", project_id)
        .limit(1)
        .execute()
    )
    project = response.data[0] if response.data else None
    return project.get("status") if project else None


def update_project_status(project_id: int, status: str) -> dict:
    supabase = get_supabase_client()
    current_status = fetch_project_status(project_id)
    response = (
        supabase.table("projects")
        .update({"status": status})
        .eq("project_id", project_id)
        .execute()
    )

    updated = response.data[0] if response.data else None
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
